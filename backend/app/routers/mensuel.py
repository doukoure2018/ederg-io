"""Suivi mensuel : un tableau jour par jour, comparé aux objectifs du mois."""

import calendar
from datetime import date, timedelta

from fastapi import APIRouter
from sqlalchemy import case, distinct, func, select
from sqlalchemy.orm import Session

from app.deps import Commercial, Db, Lecteur, erreur, journaliser
from app.models import ImportRapport, ObjectifMensuel, PointDeVente, RapportLigne, Utilisateur
from app.routers.tableau import _OPERATION, _TNT, JOUR, REABONNEMENTS, activite_par_pdv, couverture, dans_la_periode
from app.schemas import ChiffresMensuels, JourMensuel, ObjectifPdv, ObjectifsPdv, RapportMensuel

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
    """Pour chaque jour couvert par un rapport en vigueur : (import, les chiffres du jour).

    Le jour est celui de l'opération : un rapport hebdomadaire ou mensuel se répartit sur ses jours.
    """
    creat = RapportLigne.cmouvmt == "CREAT"
    reabo = RapportLigne.cmouvmt.in_(REABONNEMENTS)
    vad = RapportLigne.numdist.in_(select(PointDeVente.numero).where(PointDeVente.vad, PointDeVente.numero.is_not(None)))
    requete = (
        select(
            JOUR,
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
        .where(dans_la_periode(debut, fin))
        .group_by(JOUR)
    )
    chiffres = {jour: ChiffresMensuels(**dict(zip(COLONNES, valeurs))) for jour, *valeurs in db.execute(requete)}
    # Un jour couvert où il ne s'est rien passé vaut zéro : ce n'est pas un rapport manquant.
    zero = ChiffresMensuels(**dict.fromkeys(COLONNES, 0))
    return {jour: (import_id, chiffres.get(jour, zero)) for jour, import_id in couverture(db, debut, fin).items()}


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


def _somme(*valeurs: int | None) -> int | None:
    """Objectif satellite + objectif TNT ; None si aucun des deux n'est saisi."""
    saisis = [v for v in valeurs if v is not None]
    return sum(saisis) if saisis else None


def objectifs_par_pdv(db: Session, premier: date) -> ObjectifsPdv:
    """L'objectif de chaque point de vente, selon la règle du responsable commercial :

    objectif du point de vente = (son réalisé du mois précédent ÷ réalisé de tout le réseau ce mois-là)
    × objectif global du mois. Recrutements et réabonnements sont répartis séparément.
    """
    dernier = premier.replace(day=calendar.monthrange(premier.year, premier.month)[1])
    fin_reference = premier - timedelta(days=1)
    debut_reference = fin_reference.replace(day=1)

    reference = {a.numdist: a for a in activite_par_pdv(db, debut_reference, fin_reference)}
    courant = {a.numdist: a for a in activite_par_pdv(db, premier, dernier)}
    recrut = lambda a: a.recrutements + a.recrutements_tnt if a else 0  # noqa: E731
    reabo = lambda a: a.reabonnements + a.reabonnements_tnt if a else 0  # noqa: E731
    total_recrut = sum(recrut(a) for a in reference.values())
    total_reabo = sum(reabo(a) for a in reference.values())

    ligne = db.scalar(select(ObjectifMensuel).where(ObjectifMensuel.mois == premier))
    objectif_recrut = _somme(ligne.recrut_sat, ligne.recrut_tnt) if ligne else None
    objectif_reabo = _somme(ligne.reabo_sat, ligne.reabo_tnt) if ligne else None

    def part(realise: int, total: int, objectif: int | None) -> int | None:
        return round(realise / total * objectif) if objectif is not None and total else None

    pdvs = {p.numero: p for p in db.scalars(select(PointDeVente).where(PointDeVente.numero.is_not(None)))}
    numeros = {n for n, p in pdvs.items() if p.actif} | set(reference) | set(courant)
    lignes = []
    for numero in numeros:
        pdv, avant, ce_mois = pdvs.get(numero), reference.get(numero), courant.get(numero)
        lignes.append(
            ObjectifPdv(
                numdist=numero,
                nom=pdv.nom if pdv else (avant or ce_mois).nom,
                pdv_id=pdv.id if pdv else None,
                localite=pdv.localite if pdv else None,
                reference_recrut=recrut(avant),
                reference_reabo=reabo(avant),
                objectif_recrut=part(recrut(avant), total_recrut, objectif_recrut),
                objectif_reabo=part(reabo(avant), total_reabo, objectif_reabo),
                realise_recrut=recrut(ce_mois),
                realise_reabo=reabo(ce_mois),
            )
        )
    lignes.sort(key=lambda l: (-l.reference_reabo, -l.reference_recrut, l.nom or ""))
    return ObjectifsPdv(
        mois=premier,
        mois_reference=debut_reference,
        reference_jours_importes=len(couverture(db, debut_reference, fin_reference)),
        reference_jours=fin_reference.day,
        objectif_recrut=objectif_recrut,
        objectif_reabo=objectif_reabo,
        total_reference_recrut=total_recrut,
        total_reference_reabo=total_reabo,
        points_de_vente=lignes,
    )


@router.get("/{mois}")
def lire(mois: str, db: Db, _: Lecteur) -> RapportMensuel:
    return rapport_mensuel(db, premier_du_mois(mois))


@router.get("/{mois}/points-de-vente")
def lire_objectifs_par_pdv(mois: str, db: Db, _: Lecteur) -> ObjectifsPdv:
    return objectifs_par_pdv(db, premier_du_mois(mois))


@router.put("/{mois}/objectifs")
def definir_objectifs(mois: str, donnees: ChiffresMensuels, db: Db, acteur: Commercial) -> RapportMensuel:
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
