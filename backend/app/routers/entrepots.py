from fastapi import APIRouter
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.deps import Db, Gestionnaire, erreur, journaliser
from app.fichiers import normaliser_numero
from app.models import Decodeur, Entrepot, EtatDecodeur, MouvementStock, PointDeVente
from app.schemas import (
    EntreeBilan,
    EntreeStock,
    EntrepotCreation,
    EntrepotLu,
    EntrepotModification,
    RejetEntree,
)

router = APIRouter(prefix="/api/entrepots", tags=["entrepôts"])

EN_ENTREPOT = EtatDecodeur.EN_ENTREPOT.value
RESERVE = EtatDecodeur.RESERVE.value
RETIRE = EtatDecodeur.RETIRE.value


def _compteurs(db: Session) -> dict[int, tuple[int, int]]:
    lignes = db.execute(
        select(
            Decodeur.entrepot_id,
            func.sum(case((Decodeur.etat == EN_ENTREPOT, 1), else_=0)),
            func.sum(case((Decodeur.etat == RESERVE, 1), else_=0)),
        )
        .where(Decodeur.entrepot_id.is_not(None), Decodeur.etat.in_([EN_ENTREPOT, RESERVE]))
        .group_by(Decodeur.entrepot_id)
    )
    return {entrepot_id: (int(stock), int(reserves)) for entrepot_id, stock, reserves in lignes}


def _lu(entrepot: Entrepot, compteurs: dict[int, tuple[int, int]]) -> EntrepotLu:
    en_stock, reserves = compteurs.get(entrepot.id, (0, 0))
    return EntrepotLu(
        id=entrepot.id,
        nom=entrepot.nom,
        localite=entrepot.localite,
        actif=entrepot.actif,
        en_stock=en_stock,
        reserves=reserves,
    )


def _trouver(db: Session, entrepot_id: int) -> Entrepot:
    entrepot = db.get(Entrepot, entrepot_id, with_for_update=True)
    if entrepot is None:
        raise erreur(404, "ENTREPOT_INTROUVABLE", "Cet entrepôt n'existe pas.")
    return entrepot


def _nom_libre(db: Session, nom: str, sauf_id: int | None = None) -> None:
    requete = select(Entrepot.id).where(func.lower(Entrepot.nom) == nom.lower())
    if sauf_id is not None:
        requete = requete.where(Entrepot.id != sauf_id)
    if db.scalar(requete) is not None:
        raise erreur(409, "NOM_DEJA_UTILISE", f"Un entrepôt s'appelle déjà « {nom} ».")


@router.get("")
def lister(db: Db, _: Gestionnaire) -> list[EntrepotLu]:
    compteurs = _compteurs(db)
    entrepots = db.scalars(select(Entrepot).order_by(Entrepot.actif.desc(), Entrepot.nom))
    return [_lu(e, compteurs) for e in entrepots]


@router.get("/{entrepot_id}")
def lire(entrepot_id: int, db: Db, _: Gestionnaire) -> EntrepotLu:
    entrepot = db.get(Entrepot, entrepot_id)
    if entrepot is None:
        raise erreur(404, "ENTREPOT_INTROUVABLE", "Cet entrepôt n'existe pas.")
    return _lu(entrepot, _compteurs(db))


@router.post("", status_code=201)
def creer(donnees: EntrepotCreation, db: Db, acteur: Gestionnaire) -> EntrepotLu:
    _nom_libre(db, donnees.nom)
    entrepot = Entrepot(nom=donnees.nom, localite=donnees.localite)
    db.add(entrepot)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise erreur(409, "NOM_DEJA_UTILISE", f"Un entrepôt s'appelle déjà « {donnees.nom} ».")
    journaliser(db, acteur, "ENTREPOT_CREE", entrepot, {"nom": entrepot.nom})
    db.commit()
    return _lu(entrepot, {})


@router.patch("/{entrepot_id}")
def modifier(entrepot_id: int, donnees: EntrepotModification, db: Db, acteur: Gestionnaire) -> EntrepotLu:
    entrepot = _trouver(db, entrepot_id)
    champs = donnees.model_dump(exclude_unset=True)
    compteurs = _compteurs(db)

    if champs.get("nom") is not None and champs["nom"] != entrepot.nom:
        _nom_libre(db, champs["nom"], entrepot.id)
        entrepot.nom = champs["nom"]
    if "localite" in champs:
        entrepot.localite = champs["localite"]
    if champs.get("actif") is not None and champs["actif"] != entrepot.actif:
        if not champs["actif"] and sum(compteurs.get(entrepot.id, (0, 0))) > 0:
            raise erreur(
                409,
                "ENTREPOT_NON_VIDE",
                "Cet entrepôt contient encore des décodeurs : il ne peut pas être désactivé.",
            )
        entrepot.actif = champs["actif"]

    journaliser(db, acteur, "ENTREPOT_MODIFIE", entrepot, {k: v for k, v in champs.items()})
    db.commit()
    return _lu(entrepot, compteurs)


def _lieu(db: Session, decodeur: Decodeur) -> str:
    if decodeur.etat in (EN_ENTREPOT, RESERVE):
        nom = db.scalar(select(Entrepot.nom).where(Entrepot.id == decodeur.entrepot_id))
        return f"dans l'entrepôt « {nom} »"
    if decodeur.etat == EtatDecodeur.CHEZ_PDV.value:
        nom = db.scalar(select(PointDeVente.nom).where(PointDeVente.id == decodeur.pdv_id))
        return f"chez le point de vente « {nom} »"
    return "comme vendu"


@router.post("/{entrepot_id}/entrees")
def entrer_en_stock(entrepot_id: int, donnees: EntreeStock, db: Db, acteur: Gestionnaire) -> EntreeBilan:
    """Entrée de décodeurs en entrepôt. Les lignes valides sont enregistrées, les autres expliquées."""
    entrepot = _trouver(db, entrepot_id)
    if not entrepot.actif:
        raise erreur(409, "ENTREPOT_INACTIF", "Cet entrepôt est désactivé.")

    rejets: list[RejetEntree] = []
    candidats: list[tuple[int, str, str | None]] = []
    numeros_vus: set[str] = set()
    for i, ligne in enumerate(donnees.lignes, start=1):
        numero, motif = normaliser_numero(ligne.numero)
        carte = None
        if motif is None and ligne.numero_carte and ligne.numero_carte.strip():
            carte, motif_carte = normaliser_numero(ligne.numero_carte)
            motif = f"Numéro de carte : {motif_carte}" if motif_carte else None
        if motif is None and (numero in numeros_vus or (carte and carte in numeros_vus)):
            motif = "En double dans cette saisie."
        if motif is None and carte == numero:
            carte = None
        if motif:
            rejets.append(RejetEntree(ligne=i, numero=ligne.numero.strip()[:60], motif=motif))
            continue
        numeros_vus.add(numero)
        if carte:
            numeros_vus.add(carte)
        candidats.append((i, numero, carte))

    # Un numéro déjà connu, que ce soit comme numéro principal ou comme numéro de carte, bloque la ligne.
    connus: dict[str, Decodeur] = {}
    if numeros_vus:
        requete = select(Decodeur).where(
            Decodeur.numero.in_(numeros_vus) | Decodeur.numero_carte.in_(numeros_vus)
        )
        for decodeur in db.scalars(requete if donnees.simulation else requete.with_for_update()):
            connus[decodeur.numero] = decodeur
            if decodeur.numero_carte:
                connus[decodeur.numero_carte] = decodeur

    nouveaux: list[Decodeur] = []
    reactives: list[Decodeur] = []
    for i, numero, carte in candidats:
        existant = connus.get(numero) or (connus.get(carte) if carte else None)
        if existant is None:
            nouveaux.append(Decodeur(numero=numero, numero_carte=carte, etat=EN_ENTREPOT, entrepot_id=entrepot.id))
        elif existant.etat == RETIRE and existant.numero == numero:
            # Retiré par erreur puis ressaisi : il revient en stock avec son historique.
            reactives.append(existant)
        else:
            rejets.append(RejetEntree(ligne=i, numero=numero, motif=f"Déjà enregistré {_lieu(db, existant)}."))

    if not donnees.simulation and (nouveaux or reactives):
        for decodeur in reactives:
            decodeur.etat = EN_ENTREPOT
            decodeur.entrepot_id = entrepot.id
            decodeur.pdv_id = None
        db.add_all(nouveaux)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            raise erreur(409, "SAISIE_CONCURRENTE", "Ces numéros viennent d'être saisis par ailleurs. Réessayez.")
        db.add_all(
            MouvementStock(
                decodeur_id=d.id,
                type="ENTREE",
                entrepot_id=entrepot.id,
                acteur_id=acteur.id,
                commentaire=donnees.commentaire,
            )
            for d in nouveaux + reactives
        )
        journaliser(db, acteur, "STOCK_ENTREE", entrepot, {"decodeurs": len(nouveaux) + len(reactives)})
        db.commit()

    return EntreeBilan(
        simulation=donnees.simulation,
        acceptes=len(nouveaux) + len(reactives),
        rejets=sorted(rejets, key=lambda r: r.ligne),
    )
