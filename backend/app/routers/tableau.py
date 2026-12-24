from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import String, case, distinct, func, select
from sqlalchemy.orm import Session

from app.deps import Db, Gestionnaire, Lecteur, erreur, journaliser
from app.models import (
    Commande,
    Decodeur,
    Entrepot,
    EtatDecodeur,
    ImportRapport,
    Parametre,
    PointDeVente,
    RapportLigne,
    MouvementEntrepot,
    Recrutement,
)
from app.routers.entrepots import compteurs_par_type
from app.types_decodeur import TYPES
from app.stock_pdv import stocks_pdv, ventes_sur_depart
from app.schemas import (
    ActivitePdv,
    AFaire,
    AlerteEntrepot,
    AlertePdv,
    JourActivite,
    PerformanceJour,
    PerformancePdv,
    Performances,
    Seuils,
    StockGlobal,
    TableauDeBord,
)

router = APIRouter(prefix="/api", tags=["tableau de bord"])

SEUILS_PAR_DEFAUT = Seuils(seuil_pdv=3, seuil_entrepot=20)
REABONNEMENTS = ("REAAP", "REAAV")


def lire_seuils(db: Session) -> Seuils:
    valeurs = dict(db.execute(select(Parametre.cle, Parametre.valeur)).all())
    return Seuils(
        seuil_pdv=int(valeurs.get("seuil_pdv", SEUILS_PAR_DEFAUT.seuil_pdv)),
        seuil_entrepot=int(valeurs.get("seuil_entrepot", SEUILS_PAR_DEFAUT.seuil_entrepot)),
    )


# Le titre du tableau dans le rapport : « Groupe 7 - RECEPTION PAR TNT ». Tout le reste est du satellite (KU).
_TNT = func.upper(func.coalesce(RapportLigne.groupe, "")).like("%TNT%")


# Un recrutement = un abonné un jour donné (Canal+ écrit trois lignes à quelques secondes d'écart). Le même
# abonné recruté deux jours différents du mois compte deux fois, comme dans le classeur « calcul objectif ».
RECRUE = func.concat(RapportLigne.numabo, "|", func.coalesce(func.cast(func.date(RapportLigne.date_mouvement), String), ""))


def _abonnes(mouvements: tuple[str, ...], tnt: bool):
    """Nombre de recrutements (abonné et jour) pour ces codes mouvement, côté satellite ou côté TNT."""
    return func.count(distinct(case((RapportLigne.cmouvmt.in_(mouvements) & (_TNT if tnt else ~_TNT), RECRUE))))


# Une opération de réabonnement = un abonné à un instant donné. Canal+ écrit plusieurs lignes pour la même
# opération (offre, taxe, options) : elles portent le même abonné et la même heure. Un abonné qui
# réabonne trois fois dans la journée compte donc trois fois, comme dans le rapport.
_OPERATION = func.concat(RapportLigne.numabo, "|", func.coalesce(func.cast(RapportLigne.date_mouvement, String), ""))


def _operations(mouvements: tuple[str, ...], tnt: bool | None):
    condition = RapportLigne.cmouvmt.in_(mouvements)
    if tnt is not None:
        condition = condition & (_TNT if tnt else ~_TNT)
    return func.count(distinct(case((condition, _OPERATION))))


_COMPTEURS = (
    _abonnes(("CREAT",), False),
    _abonnes(("CREAT",), True),
    _operations(REABONNEMENTS, False),
    _operations(REABONNEMENTS, True),
    _operations(("MODART",), None),
    _operations(("PREST",), None),
    _operations(("PAYECH",), None),
)


# Le jour d'une ligne est celui de l'opération, pas celui du rapport : un rapport hebdomadaire ou mensuel
# se répartit ainsi sur ses jours. Borné à la période du rapport ; sans heure, le premier jour du rapport.
JOUR = func.least(
    func.greatest(func.coalesce(func.date(RapportLigne.date_mouvement), ImportRapport.date_debut), ImportRapport.date_debut),
    ImportRapport.date_fin,
)


def dans_la_periode(debut: date, fin: date):
    """Les lignes des rapports en vigueur dont l'opération tombe entre ces deux jours."""
    return (
        (ImportRapport.statut == "ACTIF")
        & (ImportRapport.date_debut <= fin)
        & (ImportRapport.date_fin >= debut)
        & (JOUR >= debut)
        & (JOUR <= fin)
    )


def couverture(db: Session, debut: date, fin: date) -> dict[date, int]:
    """Chaque jour de la période couvert par un rapport en vigueur → l'import qui le couvre."""
    jours: dict[date, int] = {}
    for import_id, du, au in db.execute(
        select(ImportRapport.id, ImportRapport.date_debut, ImportRapport.date_fin).where(
            ImportRapport.statut == "ACTIF", ImportRapport.date_debut <= fin, ImportRapport.date_fin >= debut
        )
    ):
        jour = max(du, debut)
        while jour <= min(au, fin):
            jours[jour] = import_id
            jour += timedelta(days=1)
    return jours


def activite_par_pdv(db: Session, debut: date, fin: date, limite: int | None = None) -> list[ActivitePdv]:
    """Recrutements (en abonnés) et réabonnements (en opérations) par point de vente, jamais en lignes.

    Recrutement = mouvement CREAT du groupe KU (satellite). Les CREAT du tableau TNT sont comptés à part.
    """
    rec, rec_tnt, rea, rea_tnt, mod, pre, ech = _COMPTEURS
    requete = (
        select(
            RapportLigne.numdist,
            func.max(RapportLigne.nomdist),
            func.max(PointDeVente.id),
            rec,
            rec_tnt,
            rea,
            rea_tnt,
            mod,
            pre,
            ech,
            func.coalesce(func.sum(RapportLigne.montant_ttc), 0),
        )
        .join(ImportRapport, ImportRapport.id == RapportLigne.import_id)
        .outerjoin(PointDeVente, PointDeVente.numero == RapportLigne.numdist)
        .where(dans_la_periode(debut, fin))
        .group_by(RapportLigne.numdist)
        .order_by((rec + rec_tnt).desc(), (rea + rea_tnt).desc(), RapportLigne.numdist)
    )
    if limite:
        requete = requete.limit(limite)
    return [
        ActivitePdv(
            numdist=n, nom=nom, pdv_id=pdv_id, recrutements=a, recrutements_tnt=b, reabonnements=c, reabonnements_tnt=d,
            modifications=m, prestations=p, echanges=e,
            montant_ttc=float(montant),
        )
        for n, nom, pdv_id, a, b, c, d, m, p, e, montant in db.execute(requete)
    ]


def activite_par_jour(db: Session, debut: date, fin: date) -> list[PerformanceJour]:
    """La même chose, jour par jour : la date est celle de l'opération."""
    rec, rec_tnt, rea, rea_tnt, mod, pre, ech = _COMPTEURS
    requete = (
        select(
            JOUR,
            RapportLigne.numdist,
            func.max(RapportLigne.nomdist),
            func.max(PointDeVente.id),
            func.max(PointDeVente.nom),
            rec,
            rec_tnt,
            rea,
            rea_tnt,
            mod,
            pre,
            ech,
        )
        .join(ImportRapport, ImportRapport.id == RapportLigne.import_id)
        .outerjoin(PointDeVente, PointDeVente.numero == RapportLigne.numdist)
        .where(dans_la_periode(debut, fin))
        .group_by(JOUR, RapportLigne.numdist)
        .having((rec + rec_tnt + rea + rea_tnt + mod + pre + ech) > 0)
        .order_by(JOUR.desc(), (rec + rec_tnt).desc(), (rea + rea_tnt).desc(), RapportLigne.numdist)
    )
    return [
        PerformanceJour(
            jour=jour, numdist=n, nom=nom_pdv or nom, pdv_id=pdv_id,
            recrutements=a, recrutements_tnt=b, reabonnements=c, reabonnements_tnt=d,
            modifications=m, prestations=p, echanges=e,
        )
        for jour, n, nom, pdv_id, nom_pdv, a, b, c, d, m, p, e in db.execute(requete)
    ]


@router.get("/tableau-de-bord")
def tableau_de_bord(db: Db, _: Lecteur, jours: Annotated[int, Query(ge=1, le=365)] = 30) -> TableauDeBord:
    seuils = lire_seuils(db)
    aujourd_hui = date.today()
    debut = aujourd_hui - timedelta(days=jours)

    etats = dict(db.execute(select(Decodeur.etat, func.count()).group_by(Decodeur.etat)).all())
    stock_par_type = compteurs_par_type(db)
    par_entrepot = {e: (sum(d for d, _ in t.values()), sum(r for _, r in t.values())) for e, t in stock_par_type.items()}
    par_pdv = stocks_pdv(db)
    stock = StockGlobal(
        en_entrepot=sum(libres for libres, _ in par_entrepot.values()),
        reserves=etats.get(EtatDecodeur.RESERVE.value, 0),
        # Décodeurs numérotés et reste du stock de départ, confondus.
        chez_pdv=sum(s.stock for s in par_pdv.values()),
        vendus=sum(s.vendus for s in par_pdv.values()),
        en_entrepot_par_type={t: sum(e.get(t, (0, 0))[0] for e in stock_par_type.values()) for t in TYPES},
        chez_pdv_par_type={
            "SAT": sum(s.stock - s.tnt - s.nu for s in par_pdv.values()),
            "TNT": sum(s.tnt for s in par_pdv.values()),
            "NU": sum(s.nu for s in par_pdv.values()),
        },
    )

    commandes = dict(
        db.execute(
            select(Commande.statut, func.count())
            .where(Commande.statut.in_(("A_PREPARER", "PREPAREE")))
            .group_by(Commande.statut)
        ).all()
    )
    ecarts = db.scalar(
        select(func.count())
        .select_from(Recrutement)
        .join(ImportRapport, ImportRapport.id == Recrutement.import_id)
        .where(ImportRapport.statut == "ACTIF", Recrutement.ecart.is_not(None), Recrutement.traite_le.is_(None))
    )
    dernier = db.scalar(select(func.max(ImportRapport.date_fin)).where(ImportRapport.statut == "ACTIF"))
    # Le rapport d'une journée arrive le lendemain matin : on attend donc celui d'hier.
    retard = max(0, (aujourd_hui - timedelta(days=1) - dernier).days) if dernier else 0

    # Stock bas : seulement les points de vente qui ont déjà détenu quelque chose (livraison ou stock
    # de départ), sinon tous ceux qui n'ont jamais rien eu seraient en alerte à zéro.
    ventes = dict(
        db.execute(
            select(Decodeur.pdv_id, func.count())
            .join(Recrutement, Recrutement.decodeur_id == Decodeur.id)
            .join(ImportRapport, ImportRapport.id == Recrutement.import_id)
            .where(ImportRapport.statut == "ACTIF", ImportRapport.date_debut >= debut, Recrutement.stock_modifie)
            .group_by(Decodeur.pdv_id)
        ).all()
    )
    for pdv_id, nombre in ventes_sur_depart(db, depuis=debut).items():
        ventes[pdv_id] = ventes.get(pdv_id, 0) + nombre
    commandes_ouvertes = set(
        db.scalars(select(Commande.pdv_id).where(Commande.statut.in_(("A_PREPARER", "PREPAREE"))))
    )
    bas = [pdv_id for pdv_id, s in par_pdv.items() if s.stock <= seuils.seuil_pdv]
    pdvs_bas = sorted(
        (
            AlertePdv(
                id=p.id,
                numero=p.numero,
                nom=p.nom,
                localite=p.localite,
                stock=par_pdv[p.id].stock,
                ventes_periode=ventes.get(p.id, 0),
                commande_en_cours=p.id in commandes_ouvertes,
            )
            for p in db.scalars(select(PointDeVente).where(PointDeVente.actif, PointDeVente.id.in_(bas)))
        ),
        key=lambda a: (a.stock, -a.ventes_periode, a.nom),
    )[:100]

    # Un type n'est surveillé que dans les entrepôts qui en ont déjà reçu : sinon tous seraient en alerte TNT.
    recus = set(db.execute(select(MouvementEntrepot.entrepot_id, MouvementEntrepot.type_decodeur).distinct()).all())
    entrepots_bas = []
    for e in db.scalars(select(Entrepot).where(Entrepot.actif).order_by(Entrepot.nom)):
        libres = {t: stock_par_type.get(e.id, {}).get(t, (0, 0))[0] for t in TYPES}
        types_bas = [t for t in TYPES if (e.id, t) in recus and libres[t] <= seuils.seuil_entrepot]
        if sum(libres.values()) <= seuils.seuil_entrepot or types_bas:
            entrepots_bas.append(
                AlerteEntrepot(id=e.id, nom=e.nom, en_stock=sum(libres.values()), par_type=libres, types_bas=types_bas)
            )

    reabos = dict(
        db.execute(
            select(RapportLigne.import_id, _operations(REABONNEMENTS, None))
            .join(ImportRapport, ImportRapport.id == RapportLigne.import_id)
            .where(
                ImportRapport.statut == "ACTIF",
                ImportRapport.date_debut >= debut,
                RapportLigne.cmouvmt.in_(REABONNEMENTS),
            )
            .group_by(RapportLigne.import_id)
        ).all()
    )
    activite = [
        JourActivite(
            import_id=i.id,
            jour=i.date_debut,
            jour_fin=i.date_fin,
            recrutements=i.nb_recrutements,
            recrutements_tnt=i.nb_recrutements_tnt,
            reabonnements=reabos.get(i.id, 0),
            ecarts=i.nb_ecarts,
        )
        for i in db.scalars(
            select(ImportRapport)
            .where(ImportRapport.statut == "ACTIF", ImportRapport.date_debut >= debut)
            .order_by(ImportRapport.date_debut.desc())
        )
    ]

    return TableauDeBord(
        jours=jours,
        seuils=seuils,
        stock=stock,
        a_faire=AFaire(
            commandes_a_preparer=commandes.get("A_PREPARER", 0),
            commandes_a_valider=commandes.get("PREPAREE", 0),
            ecarts_a_traiter=ecarts,
            dernier_rapport=dernier,
            jours_sans_rapport=retard,
        ),
        pdvs_stock_bas=pdvs_bas,
        entrepots_stock_bas=entrepots_bas,
        activite=activite,
        meilleurs_pdvs=activite_par_pdv(db, debut, aujourd_hui, limite=10),
    )


@router.put("/parametres/seuils")
def regler_seuils(donnees: Seuils, db: Db, acteur: Gestionnaire) -> Seuils:
    for cle, valeur in donnees.model_dump().items():
        db.merge(Parametre(cle=cle, valeur=str(valeur)))
    journaliser(db, acteur, "SEUILS_MODIFIES", details=donnees.model_dump())
    db.commit()
    return lire_seuils(db)


@router.get("/performances")
def performances(db: Db, _: Lecteur, du: date | None = None, au: date | None = None) -> Performances:
    """Recrutements et réabonnements de chaque point de vente sur une période, du plus actif au moins actif.

    Les points de vente actifs qui n'ont rien fait figurent aussi, à zéro : c'est une information.
    """
    au = au or date.today()
    du = du or au - timedelta(days=29)
    if du > au:
        raise erreur(422, "PERIODE_INVALIDE", "La date de début est après la date de fin.")
    stocks = stocks_pdv(db)
    pdvs = {p.numero: p for p in db.scalars(select(PointDeVente)) if p.numero}
    lignes = [
        PerformancePdv(
            numdist=a.numdist,
            nom=(pdvs[a.numdist].nom if a.numdist in pdvs else a.nom),
            pdv_id=a.pdv_id,
            localite=pdvs[a.numdist].localite if a.numdist in pdvs else None,
            recrutements=a.recrutements,
            recrutements_tnt=a.recrutements_tnt,
            reabonnements=a.reabonnements,
            reabonnements_tnt=a.reabonnements_tnt,
            modifications=a.modifications,
            prestations=a.prestations,
            echanges=a.echanges,
            stock=stocks[a.pdv_id].stock if a.pdv_id in stocks else None,
        )
        for a in activite_par_pdv(db, du, au)
    ]
    vus = {ligne.numdist for ligne in lignes}
    lignes += [
        PerformancePdv(
            numdist=p.numero, nom=p.nom, pdv_id=p.id, localite=p.localite,
            recrutements=0, recrutements_tnt=0, reabonnements=0, reabonnements_tnt=0,
            stock=stocks[p.id].stock if p.id in stocks else 0,
        )
        for p in pdvs.values()
        if p.actif and p.numero not in vus
    ]
    lignes.sort(key=lambda l: (-l.recrutements, -l.recrutements_tnt, -l.reabonnements - l.reabonnements_tnt, l.nom or ""))
    return Performances(
        du=du,
        au=au,
        jours_couverts=sorted(couverture(db, du, au)),
        recrutements=sum(l.recrutements for l in lignes),
        recrutements_tnt=sum(l.recrutements_tnt for l in lignes),
        reabonnements=sum(l.reabonnements for l in lignes),
        reabonnements_tnt=sum(l.reabonnements_tnt for l in lignes),
        modifications=sum(l.modifications for l in lignes),
        prestations=sum(l.prestations for l in lignes),
        echanges=sum(l.echanges for l in lignes),
        points_de_vente=lignes,
        par_jour=activite_par_jour(db, du, au),
    )
