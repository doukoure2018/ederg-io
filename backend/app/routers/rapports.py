import hashlib
from datetime import date, timedelta
from collections import Counter

from fastapi import APIRouter, Form, UploadFile
from sqlalchemy import delete, func, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.deps import Db, Gestionnaire, Lecteur, Pilote, erreur, journaliser
from app.fichiers import lire_tableau
from app.models import (
    Decodeur,
    EtatDecodeur,
    ImportRapport,
    MouvementEntrepot,
    MouvementStock,
    PointDeVente,
    RapportLigne,
    Recrutement,
    Role,
    Utilisateur,
    maintenant,
)
from app.rapport import RapportLu, analyser, est_tnt, sans_les_jours
from app.stock_pdv import ventes_sur_depart
from app.schemas import (
    ImportBilan,
    ImportLu,
    ImportRemplace,
    LieuCourt,
    PdvInconnu,
    RecrutementLu,
    TraitementEcart,
)

router = APIRouter(prefix="/api", tags=["rapport journalier"])

CHEZ_PDV = EtatDecodeur.CHEZ_PDV.value
VENDU = EtatDecodeur.VENDU.value


def _periode(import_: ImportRapport | RapportLu) -> str:
    debut, fin = import_.date_debut.strftime("%d/%m/%Y"), import_.date_fin.strftime("%d/%m/%Y")
    return debut if debut == fin else f"{debut} au {fin}"


def _defaire(db: Session, import_: ImportRapport, statut: str, acteur: Utilisateur) -> dict[tuple[str, str], Recrutement]:
    """Annule les effets d'un import sur le stock. Retourne ses écarts déjà traités, pour les reporter."""
    recrutements = db.scalars(select(Recrutement).where(Recrutement.import_id == import_.id)).all()
    modifies = [r.decodeur_id for r in recrutements if r.stock_modifie and r.decodeur_id]
    if modifies:
        decodeurs = db.scalars(select(Decodeur).where(Decodeur.id.in_(modifies)).with_for_update())
        for decodeur in decodeurs:
            if decodeur.etat == VENDU:
                decodeur.etat = CHEZ_PDV
                db.add(
                    MouvementStock(
                        decodeur_id=decodeur.id,
                        type="ANNULATION_VENTE",
                        pdv_id=decodeur.pdv_id,
                        acteur_id=acteur.id,
                        commentaire=f"Rapport du {_periode(import_)} {'réimporté' if statut == 'REMPLACE' else 'annulé'}",
                    )
                )
    traites = {(r.numabo, r.numcarte): r for r in recrutements if r.traite_le}
    for recrutement in traites.values():
        db.expunge(recrutement)
    db.execute(delete(Recrutement).where(Recrutement.import_id == import_.id))
    db.execute(delete(RapportLigne).where(RapportLigne.import_id == import_.id))
    import_.statut = statut
    import_.cloture_le = maintenant()
    db.flush()
    return traites


def debut_du_suivi(db: Session) -> date | None:
    """Le jour où le stock a commencé à être suivi : première entrée en entrepôt ou premier stock de départ."""
    entree = db.scalar(select(func.min(MouvementEntrepot.cree_le)))
    depart = db.scalar(select(func.min(PointDeVente.stock_depart_le)))
    jours = [j for j in (entree.date() if entree else None, depart) if j]
    return min(jours) if jours else None


def _rapprocher(db: Session, import_: ImportRapport, rapport: RapportLu, acteur: Utilisateur) -> list[Recrutement]:
    """Confronte chaque recrutement au stock. Seul un décodeur détenu par un point de vente passe à VENDU."""
    if import_.historique:
        # Rapport d'avant le suivi du stock : rien n'a pu sortir d'un stock qui n'existait pas encore.
        # Les ventes sont comptées, sans décodeur vendu et sans écart.
        connus = {
            p.numero: p.id
            for p in db.scalars(select(PointDeVente).where(PointDeVente.numero.in_({r.numdist for r in rapport.recrues})))
        }
        anciens = [
            Recrutement(
                import_id=import_.id, numdist=r.numdist, nomdist=r.nomdist, pdv_id=connus.get(r.numdist),
                numabo=r.numabo, numcarte=r.numcarte, article=r.article, date_vente=r.date_vente,
                avant_stock_depart=not (r.tnt or r.echange), tnt=r.tnt, echange=r.echange,
            )
            for r in rapport.recrues
        ]
        db.add_all(anciens)
        return anciens
    cartes = {r.numcarte for r in rapport.recrues if r.numcarte}
    decodeurs: dict[str, Decodeur] = {}
    if cartes:
        requete = select(Decodeur).where(Decodeur.numero.in_(cartes) | Decodeur.numero_carte.in_(cartes))
        for decodeur in db.scalars(requete.with_for_update()):
            decodeurs[decodeur.numero] = decodeur
            if decodeur.numero_carte:
                decodeurs[decodeur.numero_carte] = decodeur
    pdvs = {
        p.numero: p
        for p in db.scalars(select(PointDeVente).where(PointDeVente.numero.in_({r.numdist for r in rapport.recrues})))
    }

    # Reste du stock de départ de chaque point de vente : une vente dont la carte est inconnue du
    # système le consomme. Quand il est épuisé, la carte inconnue redevient un écart.
    deja = ventes_sur_depart(db)
    restants = {p.id: max(0, p.stock_depart - deja.get(p.id, 0)) for p in pdvs.values()}

    detenus = {
        (pdv_id, type_decodeur): nombre
        for pdv_id, type_decodeur, nombre in db.execute(
            select(Decodeur.pdv_id, Decodeur.type, func.count())
            .where(Decodeur.etat == CHEZ_PDV, Decodeur.type.in_(("TNT", "NU")))
            .group_by(Decodeur.pdv_id, Decodeur.type)
        )
    }

    resultats = []
    for recrue in rapport.recrues:
        pdv = pdvs.get(recrue.numdist)
        decodeur = decodeurs.get(recrue.numcarte)
        ecart, stock_modifie, sur_stock_depart, avant_stock_depart = None, False, False, False
        if decodeur is None and (recrue.tnt or recrue.echange):
            # TNT et échange : le stock de départ est fait de décodeurs satellite, il n'est pas consommé.
            # C'est un écart seulement si le point de vente détient des décodeurs de ce type : l'un d'eux
            # aurait dû sortir. Sinon ce type n'est pas suivi chez lui et la ligne est seulement comptée.
            if pdv and detenus.get((pdv.id, "NU" if recrue.echange else "TNT"), 0) > 0:
                ecart = "CARTE_INCONNUE"
        elif decodeur is None:
            jour = recrue.date_vente.date() if recrue.date_vente else import_.date_debut
            if pdv and pdv.stock_depart_le and jour < pdv.stock_depart_le:
                # Vente d'avant le comptage du stock de départ : ce décodeur n'était déjà plus dans le
                # stock compté. Rien à déduire, rien à vérifier.
                avant_stock_depart = True
            elif pdv and pdv.stock_depart_le and restants[pdv.id] > 0:
                restants[pdv.id] -= 1
                sur_stock_depart = True
            else:
                ecart = "CARTE_INCONNUE"
        elif decodeur.etat == CHEZ_PDV:
            decodeur.etat = VENDU
            stock_modifie = True
            db.add(
                MouvementStock(
                    decodeur_id=decodeur.id,
                    type="VENTE",
                    pdv_id=decodeur.pdv_id,
                    acteur_id=acteur.id,
                    commentaire=f"Rapport du {_periode(import_)} — {'échange, ' if recrue.echange else ''}abonné {recrue.numabo}",
                )
            )
            if pdv is None:
                ecart = "PDV_INCONNU"
            elif decodeur.pdv_id != pdv.id:
                ecart = "PDV_DIFFERENT"
        elif decodeur.etat == VENDU:
            ecart = "DEJA_VENDU"
        elif decodeur.etat == EtatDecodeur.RETIRE.value:
            ecart = "RETIRE"
        else:
            ecart = "ENCORE_EN_ENTREPOT"
        resultats.append(
            Recrutement(
                import_id=import_.id,
                numdist=recrue.numdist,
                nomdist=recrue.nomdist,
                pdv_id=pdv.id if pdv else None,
                numabo=recrue.numabo,
                numcarte=recrue.numcarte,
                article=recrue.article,
                date_vente=recrue.date_vente,
                decodeur_id=decodeur.id if decodeur else None,
                stock_modifie=stock_modifie,
                sur_stock_depart=sur_stock_depart,
                avant_stock_depart=avant_stock_depart,
                tnt=recrue.tnt,
                echange=recrue.echange,
                ecart=ecart,
            )
        )
    db.add_all(resultats)
    return resultats


def _pdvs_inconnus(db: Session, rapport: RapportLu) -> list[PdvInconnu]:
    lignes = Counter(ligne.numdist for ligne in rapport.lignes)
    noms = {ligne.numdist: ligne.nomdist for ligne in rapport.lignes}
    recrues = Counter(r.numdist for r in rapport.recrues)
    connus = set(db.scalars(select(PointDeVente.numero).where(PointDeVente.numero.in_(lignes.keys()))))
    return [
        PdvInconnu(numero=n, nom=noms[n], lignes=lignes[n], recrutements=recrues.get(n, 0))
        for n in sorted(lignes, key=lambda n: (-recrues.get(n, 0), -lignes[n]))
        if n not in connus
    ]


@router.post("/rapports/import")
async def importer(
    fichier: UploadFile,
    db: Db,
    acteur: Pilote,
    simulation: bool = Form(True),
    remplacer: bool = Form(False),
    historique: bool = Form(False),
) -> ImportBilan:
    """Importe un rapport d'un jour, d'une semaine ou d'un mois. En simulation, rien n'est écrit.

    Un même jour n'est importé qu'une fois : un rapport qui en chevauche un autre est refusé, et seul
    un gestionnaire peut remplacer le rapport d'une période déjà importée.
    """
    tableau = await lire_tableau(fichier)
    await fichier.seek(0)
    empreinte = hashlib.sha256(await fichier.read()).hexdigest()
    rapport = analyser(tableau)

    actifs = db.scalars(
        select(ImportRapport)
        .where(
            ImportRapport.statut == "ACTIF",
            ImportRapport.date_debut <= rapport.date_fin,
            ImportRapport.date_fin >= rapport.date_debut,
        )
        .with_for_update()
    ).all()
    # Un même jour n'est importé qu'une fois. Les semaines de Canal+ vont du lundi au dimanche et chevauchent
    # les mois : les jours déjà couverts par un autre rapport sont laissés de côté, le reste est importé.
    jours = {rapport.date_debut + timedelta(days=n) for n in range((rapport.date_fin - rapport.date_debut).days + 1)}

    def restants(sauf: ImportRapport | None) -> set[date]:
        return {j for j in jours if not any(a.date_debut <= j <= a.date_fin for a in actifs if a is not sauf)}

    # Réimport d'un rapport déjà réduit : c'est l'import dont la période est ce qui reste sans lui.
    ancien = next(
        (a for a in actifs if restants(a) and (min(restants(a)), max(restants(a))) == (a.date_debut, a.date_fin)), None
    )
    a_importer = restants(ancien)
    jours_ecartes = sorted(jours - a_importer)
    lignes_lues = len(rapport.lignes)
    if not a_importer:
        raise erreur(
            409,
            "DEJA_IMPORTE",
            f"Tous les jours du rapport du {_periode(rapport)} sont déjà importés. Le même jour n'est pas importé deux fois.",
        )
    if jours_ecartes:
        rapport = sans_les_jours(rapport, set(jours_ecartes), min(a_importer), max(a_importer))
        if not rapport.lignes:
            raise erreur(
                409,
                "DEJA_IMPORTE",
                "Toutes les lignes de ce rapport concernent des jours déjà importés : il n'y a rien de nouveau à importer.",
            )
    gestionnaire = acteur.role in (Role.ADMIN.value, Role.LOGISTIQUE.value)
    auteur_ancien = db.scalar(select(Utilisateur.nom).where(Utilisateur.id == ancien.importe_par_id)) if ancien else None
    if ancien and (not gestionnaire or (not simulation and not remplacer)):
        raise erreur(
            409,
            "DEJA_IMPORTE",
            f"Le rapport du {_periode(rapport)} est déjà importé"
            f"{f' par {auteur_ancien}' if auteur_ancien else ''}, le {ancien.importe_le.strftime('%d/%m/%Y')}. "
            "Le même rapport n'est pas importé deux fois."
            + ("" if gestionnaire else " S'il doit être corrigé, la logistique peut le remplacer."),
        )
    suivi = debut_du_suivi(db)
    anterieur = suivi is None or rapport.date_fin < suivi
    if historique and not anterieur:
        raise erreur(
            422,
            "HISTORIQUE_REFUSE",
            f"Le stock est suivi depuis le {suivi.strftime('%d/%m/%Y')} : un rapport qui va au-delà de cette date "
            "doit être importé normalement, pour que ses ventes sortent du stock.",
        )

    remplace = None
    traites: dict[tuple[str, str], Recrutement] = {}
    if ancien:
        remplace = ImportRemplace(
            id=ancien.id,
            nom_fichier=ancien.nom_fichier,
            importe_le=ancien.importe_le,
            importe_par=auteur_ancien,
            identique=ancien.empreinte == empreinte,
        )
        traites = _defaire(db, ancien, "REMPLACE", acteur)

    import_ = ImportRapport(
        date_debut=rapport.date_debut,
        date_fin=rapport.date_fin,
        distributeur=rapport.distributeur,
        nom_fichier=(fichier.filename or "")[:255] or None,
        empreinte=empreinte,
        nb_lignes=len(rapport.lignes),
        mouvements=rapport.mouvements,
        historique=historique,
        importe_par_id=acteur.id,
    )
    db.add(import_)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise erreur(409, "DEJA_IMPORTE", "Ce rapport vient d'être importé par ailleurs. Rechargez la page.")

    db.execute(
        insert(RapportLigne),
        [
            {
                "import_id": import_.id,
                "no_ligne": ligne.no_ligne,
                "groupe": ligne.groupe,
                "numdist": ligne.numdist,
                "nomdist": ligne.nomdist,
                "numabo": ligne.numabo,
                "date_mouvement": ligne.date_mouvement,
                "cmouvmt": ligne.cmouvmt,
                "carticle": ligne.carticle,
                "larticle": ligne.larticle,
                "montant_ttc": ligne.montant_ttc,
                "numcarte": ligne.numcarte,
                "donnees": ligne.donnees,
            }
            for ligne in rapport.lignes
        ],
    )
    recrutements = _rapprocher(db, import_, rapport, acteur)
    for recrutement in recrutements:
        # Un écart déjà expliqué reste expliqué après un réimport, s'il est toujours le même.
        avant = traites.get((recrutement.numabo, recrutement.numcarte))
        if avant and avant.ecart == recrutement.ecart:
            recrutement.traite_le, recrutement.traite_par_id, recrutement.note = (
                avant.traite_le,
                avant.traite_par_id,
                avant.note,
            )

    ecarts = Counter(r.ecart for r in recrutements if r.ecart)
    satellite = [r for r in recrutements if not r.tnt and not r.echange]
    import_.nb_recrutements = len(satellite)
    import_.nb_recrutements_tnt = sum(1 for r in recrutements if r.tnt and not r.echange)
    import_.nb_ecarts = sum(ecarts.values())
    import_.nb_rapproches = sum(1 for r in satellite if not r.ecart)
    bilan = ImportBilan(
        simulation=simulation,
        import_id=None if simulation else import_.id,
        date_debut=rapport.date_debut,
        date_fin=rapport.date_fin,
        distributeur=rapport.distributeur,
        lignes=len(rapport.lignes),
        mouvements=rapport.mouvements,
        recrutements=import_.nb_recrutements,
        recrutements_tnt=import_.nb_recrutements_tnt,
        rapproches=import_.nb_rapproches,
        sur_stock_depart=sum(1 for r in recrutements if r.sur_stock_depart),
        avant_stock_depart=sum(1 for r in recrutements if r.avant_stock_depart),
        reabonnements=_reabonnements((l.tnt, l.cmouvmt, (l.numabo, l.date_mouvement)) for l in rapport.lignes),
        operations=_operations((l.tnt, l.cmouvmt, l.numabo, l.date_mouvement) for l in rapport.lignes),
        vad=_part_vad(db, ((l.tnt, l.cmouvmt, l.numabo, l.date_mouvement, l.numdist) for l in rapport.lignes)),
        ecarts=dict(ecarts),
        pdvs_inconnus=_pdvs_inconnus(db, rapport),
        remplace=remplace,
        remplacement_autorise=gestionnaire,
        jours_ecartes=jours_ecartes,
        lignes_ecartees=lignes_lues - len(rapport.lignes),
        # Proposé seulement quand un stock est déjà suivi : sans stock, tout rapport est sans effet de toute façon.
        anterieur_au_suivi=suivi is not None and anterieur,
        historique=historique,
    )

    if simulation:
        db.rollback()
    else:
        journaliser(
            db,
            acteur,
            "RAPPORT_IMPORTE",
            import_,
            {
                "periode": _periode(rapport), "lignes": bilan.lignes, "ecarts": import_.nb_ecarts,
                "remplace": bool(ancien), "historique": historique,
                "jours_ecartes": [j.isoformat() for j in jours_ecartes],
            },
        )
        db.commit()
    return bilan


def _reabonnements(operations) -> dict[str, dict[str, int]]:
    """Réabonnements comptés en opérations (un abonné à une heure donnée), satellite et TNT à part.

    `operations` : des triplets (tnt, code mouvement, clé de l'opération), une fois par ligne du rapport.
    """
    vus: dict[tuple[bool, str], set] = {}
    for tnt, code, cle in operations:
        if code in ("REAAP", "REAAV"):
            vus.setdefault((tnt, code), set()).add(cle)
    resultat = {}
    for nom, tnt in (("satellite", False), ("tnt", True)):
        echeance, avance = vus.get((tnt, "REAAP"), set()), vus.get((tnt, "REAAV"), set())
        resultat[nom] = {"echeance": len(echeance), "avance": len(avance), "total": len(echeance | avance)}
    return resultat


def _operations(lignes) -> dict[str, dict[str, int]]:
    """Toutes les opérations du rapport par code mouvement, satellite et TNT à part.

    `lignes` : des quadruplets (tnt, code mouvement, abonné, date). Une opération est un abonné à une heure
    donnée ; un recrutement (CREAT) est compté par abonné, comme partout ailleurs.
    """
    vus: dict[str, dict[str, set]] = {}
    for tnt, code, numabo, quand in lignes:
        cle = (numabo, quand.date() if quand else None) if code == "CREAT" else (numabo, quand)
        vus.setdefault(code, {"satellite": set(), "tnt": set()})["tnt" if tnt else "satellite"].add(cle)
    return {code: {nom: len(cles) for nom, cles in par.items()} for code, par in sorted(vus.items())}


def _lignes_import(db: Session, import_id: int) -> list[tuple]:
    lignes = db.execute(
        select(
            RapportLigne.groupe, RapportLigne.cmouvmt, RapportLigne.numabo, RapportLigne.date_mouvement, RapportLigne.numdist
        )
        .where(RapportLigne.import_id == import_id)
        .distinct()
    )
    return [(est_tnt(groupe), code, numabo, quand, numdist) for groupe, code, numabo, quand, numdist in lignes]


def _part_vad(db: Session, lignes) -> dict[str, int]:
    """Ce que les points de vente VAD ont fait dans ce rapport : recrutements satellite, TNT, et réabonnements.

    `lignes` : des quintuplets (tnt, code mouvement, abonné, date, numéro du point de vente).
    """
    numeros = set(db.scalars(select(PointDeVente.numero).where(PointDeVente.vad, PointDeVente.numero.is_not(None))))
    sat, tnt_, reabo = set(), set(), set()
    for tnt, code, numabo, quand, numdist in lignes:
        if numdist not in numeros:
            continue
        if code == "CREAT":
            (tnt_ if tnt else sat).add((numabo, quand.date() if quand else None))
        elif code in ("REAAP", "REAAV"):
            reabo.add((numabo, quand))
    return {"recrut_sat": len(sat), "recrut_tnt": len(tnt_), "reabo": len(reabo)}


def _sur_depart(db: Session, import_id: int | None = None) -> dict[int, tuple[int, int]]:
    """Par import : (ventes imputées au stock de départ, ventes antérieures à ce stock)."""
    requete = (
        select(
            Recrutement.import_id,
            func.count().filter(Recrutement.sur_stock_depart),
            func.count().filter(Recrutement.avant_stock_depart),
        )
        .where(Recrutement.sur_stock_depart | Recrutement.avant_stock_depart)
        .group_by(Recrutement.import_id)
    )
    if import_id is not None:
        requete = requete.where(Recrutement.import_id == import_id)
    return {i: (sur, avant) for i, sur, avant in db.execute(requete).all()}


def _import_lu(import_: ImportRapport, auteur: str | None, sur_depart: tuple[int, int] = (0, 0)) -> ImportLu:
    return ImportLu(
        id=import_.id,
        date_debut=import_.date_debut,
        date_fin=import_.date_fin,
        distributeur=import_.distributeur,
        nom_fichier=import_.nom_fichier,
        nb_lignes=import_.nb_lignes,
        nb_recrutements=import_.nb_recrutements,
        nb_recrutements_tnt=import_.nb_recrutements_tnt,
        nb_rapproches=import_.nb_rapproches,
        nb_sur_stock_depart=sur_depart[0],
        nb_avant_stock_depart=sur_depart[1],
        nb_ecarts=import_.nb_ecarts,
        mouvements=import_.mouvements,
        historique=import_.historique,
        statut=import_.statut,
        importe_par=auteur,
        importe_le=import_.importe_le,
    )


@router.get("/rapports")
def lister(db: Db, _: Pilote, tous: bool = False) -> list[ImportLu]:
    """Par défaut, seuls les imports en vigueur ; `tous` ajoute ceux remplacés ou annulés."""
    requete = (
        select(ImportRapport, Utilisateur.nom)
        .outerjoin(Utilisateur, Utilisateur.id == ImportRapport.importe_par_id)
        .order_by(ImportRapport.date_debut.desc(), ImportRapport.id.desc())
        .limit(400)
    )
    if not tous:
        requete = requete.where(ImportRapport.statut == "ACTIF")
    depart = _sur_depart(db)
    return [_import_lu(i, auteur, depart.get(i.id, (0, 0))) for i, auteur in db.execute(requete)]


def _trouver_import(db: Session, import_id: int, verrou: bool = False) -> ImportRapport:
    import_ = db.get(ImportRapport, import_id, with_for_update=verrou)
    if import_ is None:
        raise erreur(404, "RAPPORT_INTROUVABLE", "Cet import n'existe pas.")
    return import_


@router.get("/rapports/{import_id}")
def lire(import_id: int, db: Db, _: Pilote) -> ImportLu:
    import_ = _trouver_import(db, import_id)
    auteur = db.scalar(select(Utilisateur.nom).where(Utilisateur.id == import_.importe_par_id))
    lu = _import_lu(import_, auteur, _sur_depart(db, import_.id).get(import_.id, (0, 0)))
    lignes = _lignes_import(db, import_.id)
    lu.reabonnements = _reabonnements((tnt, code, (numabo, quand)) for tnt, code, numabo, quand, _ in lignes)
    lu.operations = _operations(ligne[:4] for ligne in lignes)
    lu.vad = _part_vad(db, lignes)
    return lu


@router.post("/rapports/{import_id}/annuler")
def annuler(import_id: int, db: Db, acteur: Gestionnaire) -> ImportLu:
    """Retire un rapport importé par erreur : les décodeurs qu'il avait vendus reviennent chez leur point de vente."""
    import_ = _trouver_import(db, import_id, verrou=True)
    if import_.statut != "ACTIF":
        raise erreur(409, "RAPPORT_INACTIF", "Cet import n'est plus en vigueur.")
    _defaire(db, import_, "ANNULE", acteur)
    journaliser(db, acteur, "RAPPORT_ANNULE", import_, {"periode": _periode(import_)})
    db.commit()
    return _import_lu(import_, db.scalar(select(Utilisateur.nom).where(Utilisateur.id == import_.importe_par_id)))


def _recrutements(db: Session, *filtres) -> list[RecrutementLu]:
    vendeur = aliased(PointDeVente)
    detenteur = aliased(PointDeVente)
    lignes = db.execute(
        select(Recrutement, ImportRapport.date_debut, vendeur.nom, detenteur.nom, Utilisateur.nom)
        .join(ImportRapport, ImportRapport.id == Recrutement.import_id)
        .outerjoin(vendeur, vendeur.id == Recrutement.pdv_id)
        .outerjoin(Decodeur, Decodeur.id == Recrutement.decodeur_id)
        .outerjoin(detenteur, detenteur.id == Decodeur.pdv_id)
        .outerjoin(Utilisateur, Utilisateur.id == Recrutement.traite_par_id)
        .where(*filtres)
        .order_by(ImportRapport.date_debut.desc(), Recrutement.numdist, Recrutement.id)
        .limit(2000)
    )
    return [
        RecrutementLu(
            id=r.id,
            import_id=r.import_id,
            date_rapport=date_rapport,
            numdist=r.numdist,
            nomdist=r.nomdist,
            pdv=LieuCourt(id=r.pdv_id, nom=nom_vendeur) if r.pdv_id and nom_vendeur else None,
            numabo=r.numabo,
            numcarte=r.numcarte,
            article=r.article,
            date_vente=r.date_vente,
            decodeur_id=r.decodeur_id,
            detenteur=nom_detenteur,
            ecart=r.ecart,
            sur_stock_depart=r.sur_stock_depart,
            avant_stock_depart=r.avant_stock_depart,
            tnt=r.tnt,
            echange=r.echange,
            traite_le=r.traite_le,
            traite_par=traite_par,
            note=r.note,
        )
        for r, date_rapport, nom_vendeur, nom_detenteur, traite_par in lignes
    ]


@router.get("/rapports/{import_id}/recrutements")
def recrutements_du_rapport(import_id: int, db: Db, _: Pilote) -> list[RecrutementLu]:
    _trouver_import(db, import_id)
    return _recrutements(db, Recrutement.import_id == import_id)


@router.get("/ecarts")
def ecarts(db: Db, _: Lecteur, traites: bool = False) -> list[RecrutementLu]:
    """Écarts des rapports en vigueur. Par défaut ceux qui restent à traiter."""
    filtres = [ImportRapport.statut == "ACTIF", Recrutement.ecart.is_not(None)]
    filtres.append(Recrutement.traite_le.is_not(None) if traites else Recrutement.traite_le.is_(None))
    return _recrutements(db, *filtres)


@router.post("/ecarts/{recrutement_id}/traiter")
def traiter(recrutement_id: int, donnees: TraitementEcart, db: Db, acteur: Gestionnaire) -> RecrutementLu:
    recrutement = db.get(Recrutement, recrutement_id, with_for_update=True)
    if recrutement is None or recrutement.ecart is None:
        raise erreur(404, "ECART_INTROUVABLE", "Cet écart n'existe pas.")
    recrutement.traite_le = maintenant()
    recrutement.traite_par_id = acteur.id
    recrutement.note = donnees.note
    db.commit()
    return _recrutements(db, Recrutement.id == recrutement_id)[0]


@router.post("/ecarts/{recrutement_id}/rouvrir")
def rouvrir(recrutement_id: int, db: Db, _: Gestionnaire) -> RecrutementLu:
    recrutement = db.get(Recrutement, recrutement_id, with_for_update=True)
    if recrutement is None or recrutement.ecart is None:
        raise erreur(404, "ECART_INTROUVABLE", "Cet écart n'existe pas.")
    recrutement.traite_le = recrutement.traite_par_id = None
    db.commit()
    return _recrutements(db, Recrutement.id == recrutement_id)[0]
