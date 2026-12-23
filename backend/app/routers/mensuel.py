"""Suivi mensuel : un tableau jour par jour, comparé aux objectifs du mois."""

import calendar
from datetime import date

from fastapi import APIRouter
from sqlalchemy import case, distinct, func, select
from sqlalchemy.orm import Session

from app.deps import Db, Gestionnaire, erreur, journaliser
from app.models import ImportRapport, ObjectifMensuel, PointDeVente, RapportLigne, Utilisateur
from app.routers.tableau import _OPERATION, _TNT, REABONNEMENTS
from app.schemas import ChiffresMensuels, JourMensuel, RapportMensuel

router = APIRouter(prefix="/api/suivi-mensuel", tags=["suivi mensuel"])

COLONNES = ("echanges", "recrut_sat", "reabo_sat", "recrut_tnt", "reabo_tnt", "recrut_vad", "recrut_vad_tnt", "reabo_vad")
# Les colonnes qui peuvent porter un objectif. Les réabonnements VAD sont seulement affichés.
AVEC_OBJECTIF = COLONNES[:-1]


def premier_du_mois(mois: str) -> date:
    """« 2026-12 » → 1er décembre 2026."""
    try:
        annee, numero = mois.split("-")
        return date(int(annee), int(numero), 1)
    except ValueError:
        raise erreur(422, "MOIS_INVALIDE", "Le mois s'écrit AAAA-MM, par exemple 2026-12.") from None


def _compte(condition, cle):
    return func.count(distinct(case((condition, cle))))


def chiffres_par_jour(db: Session, debut: date, fin: date) -> dict[date, tuple[int, ChiffresMensuels]]:
    """Pour chaque jour qui a un rapport en vigueur : (import, les sept chiffres)."""
    creat = RapportLigne.cmouvmt == "CREAT"
    reabo = RapportLigne.cmouvmt.in_(REABONNEMENTS)
    vad = RapportLigne.numdist.in_(select(PointDeVente.numero).where(PointDeVente.vad, PointDeVente.numero.is_not(None)))
    requete = (
        select(
            ImportRapport.date_debut,
            func.max(ImportRapport.id),
            _compte(RapportLigne.cmouvmt == "PAYECH", _OPERATION),
            # Un recrutement est compté par abonné, une autre opération par abonné et par heure.
            _compte(creat & ~_TNT, RapportLigne.numabo),
            _compte(reabo & ~_TNT, _OPERATION),
            _compte(creat & _TNT, RapportLigne.numabo),
            _compte(reabo & _TNT, _OPERATION),
            _compte(creat & ~_TNT & vad, RapportLigne.numabo),
            _compte(creat & _TNT & vad, RapportLigne.numabo),
            _compte(reabo & vad, _OPERATION),
        )
        .join(ImportRapport, ImportRapport.id == RapportLigne.import_id)
        .where(ImportRapport.statut == "ACTIF", ImportRapport.date_debut >= debut, ImportRapport.date_debut <= fin)
        .group_by(ImportRapport.date_debut)
    )
    return {
        jour: (import_id, ChiffresMensuels(**dict(zip(COLONNES, valeurs))))
        for jour, import_id, *valeurs in db.execute(requete)
    }


def rapport_mensuel(db: Session, premier: date) -> RapportMensuel:
    dernier = premier.replace(day=calendar.monthrange(premier.year, premier.month)[1])
    par_jour = chiffres_par_jour(db, premier, dernier)
    # Le mois en cours s'arrête à aujourd'hui ; un mois passé est montré en entier.
    limite = min(dernier, max(date.today(), max(par_jour, default=premier)))
    jours = []
    for numero in range(1, limite.day + 1):
        jour = premier.replace(day=numero)
        import_id, chiffres = par_jour.get(jour, (None, None))
        jours.append(JourMensuel(jour=jour, chiffres=chiffres, import_id=import_id))

    realise = {c: sum(getattr(ch, c) for _, ch in par_jour.values()) for c in COLONNES}
    ligne = db.scalar(select(ObjectifMensuel).where(ObjectifMensuel.mois == premier))
    objectifs = {c: getattr(ligne, c) if ligne and c in AVEC_OBJECTIF else None for c in COLONNES}
    auteur = db.get(Utilisateur, ligne.defini_par_id) if ligne and ligne.defini_par_id else None
    return RapportMensuel(
        mois=premier,
        jours=jours,
        jours_importes=len(par_jour),
        objectifs=ChiffresMensuels(**objectifs),
        objectifs_definis=any(v is not None for v in objectifs.values()),
        objectifs_par=auteur.nom if auteur else None,
        objectifs_le=ligne.modifie_le if ligne else None,
        realise=ChiffresMensuels(**realise),
        reste=ChiffresMensuels(**{c: max(0, o - realise[c]) if o is not None else None for c, o in objectifs.items()}),
        pourcentage={c: round(100 * realise[c] / o) for c, o in objectifs.items() if o},
        points_de_vente_vad=list(db.scalars(select(PointDeVente.nom).where(PointDeVente.vad).order_by(PointDeVente.nom))),
    )


@router.get("/{mois}")
def lire(mois: str, db: Db, _: Gestionnaire) -> RapportMensuel:
    return rapport_mensuel(db, premier_du_mois(mois))


@router.put("/{mois}/objectifs")
def definir_objectifs(mois: str, donnees: ChiffresMensuels, db: Db, acteur: Gestionnaire) -> RapportMensuel:
    """Définit (ou corrige) les objectifs du mois. Une colonne laissée vide n'a pas d'objectif."""
    premier = premier_du_mois(mois)
    ligne = db.scalar(select(ObjectifMensuel).where(ObjectifMensuel.mois == premier).with_for_update())
    if ligne is None:
        ligne = ObjectifMensuel(mois=premier)
        db.add(ligne)
    valeurs = donnees.model_dump()
    for colonne in AVEC_OBJECTIF:
        setattr(ligne, colonne, valeurs[colonne])
    ligne.defini_par_id = acteur.id
    db.flush()
    journaliser(db, acteur, "OBJECTIFS_MENSUELS_DEFINIS", ligne, {"mois": premier.isoformat(), **valeurs})
    db.commit()
    return rapport_mensuel(db, premier)
