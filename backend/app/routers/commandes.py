"""Approvisionnement d'un point de vente.

1. La logistique crée la commande (point de vente, entrepôt, quantité).
2. Le gestionnaire d'entrepôt scanne les décodeurs : c'est là que leur numéro est enregistré. Chacun est
   pris sur la quantité disponible de l'entrepôt et devient RESERVE.
3. Une fois le compte atteint, il envoie la commande à la logistique.
4. La logistique valide : les décodeurs sortent de l'entrepôt et passent chez le point de vente.
   Ou elle rejette : les numéros sont oubliés et la quantité redevient disponible.
"""

from fastapi import APIRouter, UploadFile
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.deps import Db, Gestionnaire, Approvisionneur, erreur, journaliser
from app.fichiers import normaliser_numero
from app.lecture_photo import LectureIndisponible, PhotoIllisible, lire_numeros
from app.models import (
    Commande,
    CommandeDecodeur,
    Decodeur,
    Entrepot,
    EtatDecodeur,
    MouvementEntrepot,
    MouvementStock,
    PointDeVente,
    Role,
    Utilisateur,
    maintenant,
)
from app.routers.entrepots import disponibles
from app.types_decodeur import LIBELLE, TYPES, type_du_numero
from app.schemas import CommandeCreation, CommandeLue, DecodeurScanne, LieuCourt, Motif, NumeroPhoto, PdvCourt, Scan

router = APIRouter(prefix="/api/commandes", tags=["commandes"])

RESERVE = EtatDecodeur.RESERVE.value
OUVERTES = ("A_PREPARER", "PREPAREE")


def _lues(db: Session, *filtres, detail: bool = False) -> list[CommandeLue]:
    createur, preparateur, cloture = aliased(Utilisateur), aliased(Utilisateur), aliased(Utilisateur)
    scannes = (
        select(func.count())
        .select_from(CommandeDecodeur)
        .where(CommandeDecodeur.commande_id == Commande.id)
        .correlate(Commande)
        .scalar_subquery()
    )
    lignes = db.execute(
        select(Commande, PointDeVente, Entrepot.nom, createur.nom, preparateur.nom, cloture.nom, scannes)
        .join(PointDeVente, PointDeVente.id == Commande.pdv_id)
        .join(Entrepot, Entrepot.id == Commande.entrepot_id)
        .outerjoin(createur, createur.id == Commande.cree_par_id)
        .outerjoin(preparateur, preparateur.id == Commande.prepare_par_id)
        .outerjoin(cloture, cloture.id == Commande.cloture_par_id)
        .where(*filtres)
        .order_by(Commande.id.desc())
        .limit(300)
    ).all()

    scannes_par_type: dict[tuple[int, str], int] = {}
    if lignes:
        for commande_id, type_decodeur, nombre in db.execute(
            select(CommandeDecodeur.commande_id, Decodeur.type, func.count())
            .join(Decodeur, Decodeur.id == CommandeDecodeur.decodeur_id)
            .where(CommandeDecodeur.commande_id.in_([ligne[0].id for ligne in lignes]))
            .group_by(CommandeDecodeur.commande_id, Decodeur.type)
        ):
            scannes_par_type[(commande_id, type_decodeur)] = nombre
    resultat = []
    for commande, pdv, entrepot, cree_par, prepare_par, cloture_par, nb in lignes:
        decodeurs = None
        if detail:
            decodeurs = [
                DecodeurScanne(id=d.id, numero=d.numero, numero_carte=d.numero_carte, type=d.type, scanne_le=le, scanne_par=par)
                for d, le, par in db.execute(
                    select(Decodeur, CommandeDecodeur.scanne_le, Utilisateur.nom)
                    .join(CommandeDecodeur, CommandeDecodeur.decodeur_id == Decodeur.id)
                    .outerjoin(Utilisateur, Utilisateur.id == CommandeDecodeur.scanne_par_id)
                    .where(CommandeDecodeur.commande_id == commande.id)
                    .order_by(CommandeDecodeur.id.desc())
                )
            ]
        resultat.append(
            CommandeLue(
                id=commande.id,
                statut=commande.statut,
                quantite=commande.quantite,
                scannes=nb,
                par_type={
                    t: {"demandes": demande, "scannes": scannes_par_type.get((commande.id, t), 0)}
                    for t, demande in commande.demandes().items()
                },
                pdv=PdvCourt(id=pdv.id, numero=pdv.numero, nom=pdv.nom, localite=pdv.localite),
                entrepot=LieuCourt(id=commande.entrepot_id, nom=entrepot),
                commentaire=commande.commentaire,
                motif=commande.motif,
                cree_par=cree_par,
                cree_le=commande.cree_le,
                prepare_par=prepare_par,
                prepare_le=commande.prepare_le,
                cloture_par=cloture_par,
                cloture_le=commande.cloture_le,
                decodeurs=decodeurs,
            )
        )
    return resultat


def _detail(db: Session, commande_id: int) -> CommandeLue:
    return _lues(db, Commande.id == commande_id, detail=True)[0]


def _son_entrepot(acteur: Utilisateur) -> int | None:
    """L'entrepôt auquel un compte « suivi entrepôt » est limité ; None = aucune limite."""
    return acteur.entrepot_id if acteur.role == Role.SUIVI_ENTREPOT.value else None


def _controler_entrepot(acteur: Utilisateur, commande: Commande) -> None:
    limite = _son_entrepot(acteur)
    if limite is not None and commande.entrepot_id != limite:
        raise erreur(403, "AUTRE_ENTREPOT", "Cette commande est préparée par un autre entrepôt que le vôtre.")


def _verrouiller(db: Session, commande_id: int, *statuts: str, acteur: Utilisateur | None = None) -> Commande:
    commande = db.get(Commande, commande_id, with_for_update=True)
    if commande is None:
        raise erreur(404, "COMMANDE_INTROUVABLE", "Cette commande n'existe pas.")
    if acteur is not None:
        _controler_entrepot(acteur, commande)
    if statuts and commande.statut not in statuts:
        raise erreur(409, "STATUT_INCOMPATIBLE", "L'état de cette commande a changé. Rechargez la page.")
    return commande


def _nb_scannes(db: Session, commande_id: int) -> int:
    return db.scalar(
        select(func.count()).select_from(CommandeDecodeur).where(CommandeDecodeur.commande_id == commande_id)
    )


@router.get("")
def lister(db: Db, acteur: Approvisionneur, ouvertes: bool = True, pdv_id: int | None = None) -> list[CommandeLue]:
    """Par défaut les commandes en cours ; `ouvertes=false` donne les 300 dernières, tous états confondus.

    Un compte « suivi entrepôt » rattaché à un entrepôt ne reçoit que les commandes de cet entrepôt.
    """
    filtres = []
    if _son_entrepot(acteur) is not None:
        filtres.append(Commande.entrepot_id == _son_entrepot(acteur))
    if ouvertes:
        filtres.append(Commande.statut.in_(OUVERTES))
    if pdv_id is not None:
        filtres.append(Commande.pdv_id == pdv_id)
    return _lues(db, *filtres)


@router.get("/{commande_id}")
def lire(commande_id: int, db: Db, acteur: Approvisionneur) -> CommandeLue:
    commande = db.get(Commande, commande_id)
    if commande is None:
        raise erreur(404, "COMMANDE_INTROUVABLE", "Cette commande n'existe pas.")
    _controler_entrepot(acteur, commande)
    return _detail(db, commande_id)


@router.post("", status_code=201)
def creer(donnees: CommandeCreation, db: Db, acteur: Gestionnaire) -> CommandeLue:
    pdv = db.get(PointDeVente, donnees.pdv_id)
    if pdv is None or not pdv.actif:
        raise erreur(400, "PDV_INDISPONIBLE", "Ce point de vente n'existe pas ou est désactivé.")
    entrepot = db.get(Entrepot, donnees.entrepot_id)
    if entrepot is None or not entrepot.actif:
        raise erreur(400, "ENTREPOT_INDISPONIBLE", "Cet entrepôt n'existe pas ou est désactivé.")
    quantites = donnees.par_type()
    total = sum(quantites.values())
    if total < 1:
        raise erreur(422, "QUANTITE_MANQUANTE", "Saisissez la quantité d'au moins un type de décodeur.")
    if total > 500:
        raise erreur(422, "QUANTITE_TROP_GRANDE", "Une commande ne dépasse pas 500 décodeurs.")
    commande = Commande(
        pdv_id=pdv.id,
        entrepot_id=entrepot.id,
        quantite=total,
        quantite_tnt=quantites["TNT"],
        quantite_nu=quantites["NU"],
        commentaire=donnees.commentaire,
        cree_par_id=acteur.id,
    )
    db.add(commande)
    db.flush()
    journaliser(db, acteur, "COMMANDE_CREEE", commande, {"pdv": pdv.nom, "quantite": commande.quantite, "par_type": quantites})
    db.commit()
    return _detail(db, commande.id)


def _lieu(db: Session, decodeur: Decodeur) -> str:
    if decodeur.etat == EtatDecodeur.CHEZ_PDV.value:
        nom = db.scalar(select(PointDeVente.nom).where(PointDeVente.id == decodeur.pdv_id))
        return f"a déjà été remis au point de vente « {nom} »"
    if decodeur.etat == EtatDecodeur.VENDU.value:
        return "est déjà vendu"
    return "a été retiré du stock"


@router.post("/lecture-photo")
def lire_photo(fichier: UploadFile, _: Approvisionneur) -> list[NumeroPhoto]:
    """Rend les numéros à 14 chiffres écrits en clair sur une photo (SMS, liste). Rien n'est enregistré."""
    contenu = fichier.file.read(12 * 1024 * 1024 + 1)
    if len(contenu) > 12 * 1024 * 1024:
        raise erreur(413, "PHOTO_TROP_LOURDE", "Cette photo est trop lourde (12 Mo au plus).")
    try:
        numeros = lire_numeros(contenu)
    except PhotoIllisible:
        raise erreur(422, "PHOTO_ILLISIBLE", "Ce fichier n'est pas une photo lisible.") from None
    except LectureIndisponible:
        raise erreur(
            503, "LECTURE_INDISPONIBLE", "La lecture de photo est indisponible pour le moment. Saisissez les numéros à la main."
        ) from None
    return [NumeroPhoto(numero=n.numero, a_verifier=n.a_verifier) for n in numeros]


@router.post("/{commande_id}/scans")
def scanner(commande_id: int, donnees: Scan, db: Db, acteur: Approvisionneur) -> CommandeLue:
    """Ajoute un décodeur à la commande : son numéro est enregistré et il est pris sur le stock de l'entrepôt."""
    commande = _verrouiller(db, commande_id, "A_PREPARER", acteur=acteur)
    numero, motif = normaliser_numero(donnees.numero)
    if motif:
        raise erreur(400, "NUMERO_INVALIDE", motif)
    # Verrou sur l'entrepôt : deux scans simultanés ne peuvent pas prendre le même dernier décodeur.
    entrepot = db.get(Entrepot, commande.entrepot_id, with_for_update=True)

    decodeur = db.scalar(
        select(Decodeur).where((Decodeur.numero == numero) | (Decodeur.numero_carte == numero)).with_for_update()
    )
    if decodeur is not None:
        if decodeur.etat != RESERVE:
            raise erreur(409, "DECODEUR_INDISPONIBLE", f"Le décodeur {numero} {_lieu(db, decodeur)}.")
        autre = db.scalar(
            select(Commande.id)
            .join(CommandeDecodeur, CommandeDecodeur.commande_id == Commande.id)
            .where(CommandeDecodeur.decodeur_id == decodeur.id, Commande.statut.in_(OUVERTES))
        )
        if autre == commande.id:
            raise erreur(409, "DEJA_SCANNE", f"Le décodeur {numero} est déjà scanné pour cette commande.")
        raise erreur(409, "DECODEUR_RESERVE", f"Le décodeur {numero} est déjà réservé pour la commande n° {autre}.")
    type_decodeur = type_du_numero(numero, donnees.type)
    libelle = LIBELLE[type_decodeur]
    demandes = commande.demandes()[type_decodeur]
    if demandes == 0:
        raise erreur(
            409,
            "TYPE_NON_COMMANDE",
            f"Le décodeur {numero} est un décodeur {libelle}, et cette commande n'en comporte pas.",
        )
    deja = db.scalar(
        select(func.count())
        .select_from(CommandeDecodeur)
        .join(Decodeur, Decodeur.id == CommandeDecodeur.decodeur_id)
        .where(CommandeDecodeur.commande_id == commande.id, Decodeur.type == type_decodeur)
    )
    if deja >= demandes:
        raise erreur(
            409,
            "COMMANDE_COMPLETE",
            f"Les {demandes} décodeur(s) {libelle} de cette commande sont déjà scannés."
            if commande.quantite != demandes
            else f"Les {commande.quantite} décodeurs de cette commande sont déjà scannés.",
        )
    if disponibles(db, entrepot.id, type_decodeur) < 1:
        raise erreur(
            409,
            "STOCK_INSUFFISANT",
            f"L'entrepôt « {entrepot.nom} » n'a plus de décodeur {libelle} disponible. Vérifiez la quantité saisie en stock.",
        )
    decodeur = Decodeur(numero=numero, type=type_decodeur, etat=RESERVE, entrepot_id=entrepot.id)
    db.add(decodeur)
    try:
        db.flush()
        db.add(CommandeDecodeur(commande_id=commande.id, decodeur_id=decodeur.id, scanne_par_id=acteur.id))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise erreur(409, "DEJA_SCANNE", f"Le décodeur {numero} vient d'être scanné par ailleurs.")
    return _detail(db, commande_id)


@router.delete("/{commande_id}/scans/{decodeur_id}")
def retirer_scan(commande_id: int, decodeur_id: int, db: Db, acteur: Approvisionneur) -> CommandeLue:
    """Retire un décodeur scanné par erreur : son numéro est oublié et il redevient disponible."""
    _verrouiller(db, commande_id, "A_PREPARER", acteur=acteur)
    lien = db.scalar(
        select(CommandeDecodeur).where(
            CommandeDecodeur.commande_id == commande_id, CommandeDecodeur.decodeur_id == decodeur_id
        )
    )
    if lien is None:
        raise erreur(404, "SCAN_INTROUVABLE", "Ce décodeur ne fait pas partie de la commande.")
    decodeur = db.get(Decodeur, decodeur_id, with_for_update=True)
    db.delete(lien)
    if decodeur.etat == RESERVE:
        db.delete(decodeur)
    db.commit()
    return _detail(db, commande_id)


@router.post("/{commande_id}/envoyer")
def envoyer(commande_id: int, db: Db, acteur: Approvisionneur) -> CommandeLue:
    """La préparation est terminée : la commande part à la logistique pour validation."""
    commande = _verrouiller(db, commande_id, "A_PREPARER", acteur=acteur)
    scannes = _nb_scannes(db, commande.id)
    if scannes != commande.quantite:
        raise erreur(
            409,
            "COMMANDE_INCOMPLETE",
            f"{scannes} décodeur(s) scanné(s) sur {commande.quantite}. Terminez le scan avant d'envoyer.",
        )
    commande.statut = "PREPAREE"
    commande.prepare_par_id = acteur.id
    commande.prepare_le = maintenant()
    db.commit()
    return _detail(db, commande_id)


def _decodeurs(db: Session, commande_id: int) -> list[Decodeur]:
    return list(
        db.scalars(
            select(Decodeur)
            .join(CommandeDecodeur, CommandeDecodeur.decodeur_id == Decodeur.id)
            .where(CommandeDecodeur.commande_id == commande_id)
            .with_for_update(of=Decodeur)
        )
    )


@router.post("/{commande_id}/valider")
def valider(commande_id: int, db: Db, acteur: Gestionnaire) -> CommandeLue:
    """Transfère les décodeurs scannés vers le point de vente."""
    commande = _verrouiller(db, commande_id, "PREPAREE")
    db.get(Entrepot, commande.entrepot_id, with_for_update=True)
    decodeurs = _decodeurs(db, commande.id)
    for decodeur in decodeurs:
        decodeur.etat = EtatDecodeur.CHEZ_PDV.value
        decodeur.pdv_id = commande.pdv_id
        decodeur.entrepot_id = None
        db.add(
            MouvementStock(
                decodeur_id=decodeur.id,
                type="TRANSFERT",
                entrepot_id=commande.entrepot_id,
                pdv_id=commande.pdv_id,
                acteur_id=acteur.id,
                commentaire=f"Commande n° {commande.id}",
            )
        )
    for type_decodeur in TYPES:
        nombre = sum(1 for d in decodeurs if d.type == type_decodeur)
        if nombre:
            db.add(
                MouvementEntrepot(
                    entrepot_id=commande.entrepot_id,
                    type="SORTIE",
                    type_decodeur=type_decodeur,
                    quantite=-nombre,
                    commande_id=commande.id,
                    acteur_id=acteur.id,
                    commentaire=f"Commande n° {commande.id}",
                )
            )
    commande.statut = "VALIDEE"
    commande.cloture_par_id = acteur.id
    commande.cloture_le = maintenant()
    journaliser(db, acteur, "COMMANDE_VALIDEE", commande, {"quantite": commande.quantite})
    db.commit()
    return _detail(db, commande_id)


@router.post("/{commande_id}/annuler")
def annuler(commande_id: int, donnees: Motif, db: Db, acteur: Gestionnaire) -> CommandeLue:
    """Annule une commande en préparation, ou rejette une commande préparée.

    Les numéros scannés sont oubliés : les décodeurs redeviennent une simple quantité disponible en entrepôt.
    """
    commande = _verrouiller(db, commande_id, *OUVERTES)
    for decodeur in _decodeurs(db, commande.id):
        if decodeur.etat == RESERVE:
            db.delete(decodeur)
    commande.statut = "REJETEE" if commande.statut == "PREPAREE" else "ANNULEE"
    commande.motif = donnees.motif
    commande.cloture_par_id = acteur.id
    commande.cloture_le = maintenant()
    journaliser(db, acteur, f"COMMANDE_{commande.statut}", commande, {"motif": donnees.motif})
    db.commit()
    return _detail(db, commande_id)
