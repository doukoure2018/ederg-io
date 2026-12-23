from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import case, distinct, func, select
from sqlalchemy.orm import Session

from app.deps import Db, Gestionnaire, journaliser
from app.models import (
    Commande,
    Decodeur,
    Entrepot,
    EtatDecodeur,
    ImportRapport,
    Parametre,
    PointDeVente,
    RapportLigne,
    Recrutement,
)
from app.routers.entrepots import compteurs
from app.stock_pdv import stocks_pdv, ventes_sur_depart
from app.schemas import (
    ActivitePdv,
    AFaire,
    AlerteEntrepot,
    AlertePdv,
    JourActivite,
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


def activite_par_pdv(db: Session, debut: date, fin: date, limite: int | None = None) -> list[ActivitePdv]:
    """Recrutements et réabonnements par point de vente, comptés en abonnés et non en lignes du rapport."""
    recrutements = func.count(distinct(case((RapportLigne.cmouvmt == "CREAT", RapportLigne.numabo))))
    reabonnements = func.count(distinct(case((RapportLigne.cmouvmt.in_(REABONNEMENTS), RapportLigne.numabo))))
    requete = (
        select(
            RapportLigne.numdist,
            func.max(RapportLigne.nomdist),
            func.max(PointDeVente.id),
            recrutements,
            reabonnements,
            func.coalesce(func.sum(RapportLigne.montant_ttc), 0),
        )
        .join(ImportRapport, ImportRapport.id == RapportLigne.import_id)
        .outerjoin(PointDeVente, PointDeVente.numero == RapportLigne.numdist)
        .where(ImportRapport.statut == "ACTIF", ImportRapport.date_debut >= debut, ImportRapport.date_fin <= fin)
        .group_by(RapportLigne.numdist)
        .order_by((recrutements + reabonnements).desc(), RapportLigne.numdist)
    )
    if limite:
        requete = requete.limit(limite)
    return [
        ActivitePdv(numdist=n, nom=nom, pdv_id=pdv_id, recrutements=rec, reabonnements=rea, montant_ttc=float(montant))
        for n, nom, pdv_id, rec, rea, montant in db.execute(requete)
    ]


@router.get("/tableau-de-bord")
def tableau_de_bord(db: Db, _: Gestionnaire, jours: Annotated[int, Query(ge=1, le=365)] = 30) -> TableauDeBord:
    seuils = lire_seuils(db)
    aujourd_hui = date.today()
    debut = aujourd_hui - timedelta(days=jours)

    etats = dict(db.execute(select(Decodeur.etat, func.count()).group_by(Decodeur.etat)).all())
    par_entrepot = compteurs(db)
    par_pdv = stocks_pdv(db)
    stock = StockGlobal(
        en_entrepot=sum(libres for libres, _ in par_entrepot.values()),
        reserves=etats.get(EtatDecodeur.RESERVE.value, 0),
        # Décodeurs numérotés et reste du stock de départ, confondus.
        chez_pdv=sum(s.stock for s in par_pdv.values()),
        vendus=sum(s.vendus for s in par_pdv.values()),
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

    entrepots_bas = [
        AlerteEntrepot(id=e.id, nom=e.nom, en_stock=par_entrepot.get(e.id, (0, 0))[0])
        for e in db.scalars(select(Entrepot).where(Entrepot.actif).order_by(Entrepot.nom))
        if par_entrepot.get(e.id, (0, 0))[0] <= seuils.seuil_entrepot
    ]

    reabos = dict(
        db.execute(
            select(RapportLigne.import_id, func.count(distinct(RapportLigne.numabo)))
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
            recrutements=i.nb_recrutements,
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
