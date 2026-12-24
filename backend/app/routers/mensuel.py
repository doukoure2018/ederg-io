"""Suivi mensuel : un tableau jour par jour, comparé aux objectifs du mois."""

import calendar
from datetime import date, timedelta

from fastapi import APIRouter
from sqlalchemy import case, distinct, func, select
from sqlalchemy.orm import Session

from app.deps import Commercial, Db, Lecteur, erreur, journaliser
from app.models import ImportRapport, ObjectifMensuel, ObjectifPdvAjuste, PointDeVente, RapportLigne, Utilisateur
from app.routers.tableau import _OPERATION, _TNT, JOUR, REABONNEMENTS, activite_par_pdv, couverture, dans_la_periode
from app.schemas import (
    AjustementObjectif, AjustementPdv, ChiffresMensuels, JourMensuel, ObjectifPdv, ObjectifsPdv, RapportMensuel,
    Signalement, VoletPdv, VoletReseau,
)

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


# Seuils des signalements, par mesure : écart mini pour « trop bas », ventes mini pour « sans objectif »,
# objectif mini pour « trop haut », volume mini pour comparer la référence aux mois d'avant.
SEUILS = {"recrut": (5, 3, 10, 5), "reabo": (20, 10, 50, 20)}
JOURS_POUR_COMPARER = 25


def _signaux(mesure: str, objectif, realise: int, avance: float, reference: int, habituel, ajuste: bool) -> list[Signalement]:
    """Pourquoi l'objectif d'un point de vente mérite d'être revu."""
    ecart, ventes, gros, volume = SEUILS[mesure]
    codes = []
    if objectif is not None:
        if objectif == 0 and realise >= ventes:
            codes.append("SANS_OBJECTIF")
        elif objectif > 0 and realise >= 1.5 * objectif and realise - objectif >= ecart:
            codes.append("TROP_BAS")
        # Très en dessous de l'avancement du réseau : moins de 30 % de ce que fait le réseau à ce jour.
        elif objectif >= gros and avance >= 0.2 and realise < 0.3 * avance * objectif:
            codes.append("TROP_HAUT")
    # Le mois de référence ne ressemble pas aux mois d'avant : trois fois moins, ou trois fois plus.
    if not ajuste and habituel is not None and max(habituel, reference) >= volume:
        if reference * 3 <= habituel or (habituel > 0 and reference >= 3 * habituel):
            codes.append("REFERENCE_INHABITUELLE")
    return [Signalement(code=c, mesure=mesure) for c in codes]


def objectifs_par_pdv(db: Session, premier: date) -> ObjectifsPdv:
    """L'objectif de chaque point de vente, selon la règle du classeur « calcul objectif » :

    objectif du point de vente = son réalisé du mois précédent ÷ objectif global du mois précédent
    × objectif global du mois. Satellite et TNT sont calculés à part, recrutements et réabonnements aussi.
    Si l'objectif du mois précédent n'a pas été saisi, on divise par le réalisé de tout le réseau.
    Le responsable commercial peut ensuite ajuster l'objectif d'un point de vente : c'est l'ajustement qui est retenu.
    """
    dernier = premier.replace(day=calendar.monthrange(premier.year, premier.month)[1])
    fin_reference = premier - timedelta(days=1)
    debut_reference = fin_reference.replace(day=1)

    reference = {a.numdist: a for a in activite_par_pdv(db, debut_reference, fin_reference)}
    courant = {a.numdist: a for a in activite_par_pdv(db, premier, dernier)}
    objectifs = db.scalar(select(ObjectifMensuel).where(ObjectifMensuel.mois == premier))
    passes = db.scalar(select(ObjectifMensuel).where(ObjectifMensuel.mois == debut_reference))
    ajustes = {a.numdist: a for a in db.scalars(select(ObjectifPdvAjuste).where(ObjectifPdvAjuste.mois == premier))}
    auteurs = dict(db.execute(select(Utilisateur.id, Utilisateur.nom).where(Utilisateur.id.in_({a.ajuste_par_id for a in ajustes.values()}))).all())

    # Les deux mois d'avant le mois de référence, s'ils sont assez couverts, disent ce qui est habituel.
    anciens, mois_de_comparaison, fin = [], [], debut_reference - timedelta(days=1)
    for _ in range(2):
        debut = fin.replace(day=1)
        if len(couverture(db, debut, fin)) >= JOURS_POUR_COMPARER:
            anciens.append({a.numdist: a for a in activite_par_pdv(db, debut, fin)})
            mois_de_comparaison.append(debut)
        fin = debut - timedelta(days=1)

    # Pour chaque volet : (champ recrutements, champ réabonnements) de l'activité, puis des objectifs.
    volets = {
        "satellite": (("recrutements", "reabonnements"), ("recrut_sat", "reabo_sat")),
        "tnt": (("recrutements_tnt", "reabonnements_tnt"), ("recrut_tnt", "reabo_tnt")),
    }
    reseau: dict[str, VoletReseau] = {}
    regles: dict[str, list[tuple]] = {}
    for nom, (champs, colonnes) in volets.items():
        valeurs, regles[nom] = {}, []
        for sorte, champ, colonne in zip(("recrut", "reabo"), champs, colonnes):
            total = sum(getattr(a, champ) for a in reference.values())
            objectif = getattr(objectifs, colonne) if objectifs else None
            passe = getattr(passes, colonne) if passes else None
            diviseur = passe or total or None
            valeurs |= {
                f"objectif_{sorte}": objectif,
                f"diviseur_{sorte}": diviseur,
                f"diviseur_{sorte}_est_objectif": bool(passe),
                f"total_reference_{sorte}": total,
            }
            # Où en est tout le réseau sur son objectif du mois : le repère pour juger un point de vente.
            avance = sum(getattr(a, champ) for a in courant.values()) / objectif if objectif else 0.0
            regles[nom].append((sorte, champ, colonne, diviseur, objectif, avance))
        reseau[nom] = VoletReseau(**valeurs)

    def volet(nom: str, numero: str) -> VoletPdv:
        fait = lambda activites, champ: getattr(activites[numero], champ) if numero in activites else 0  # noqa: E731
        ajuste, valeurs, signaux = ajustes.get(numero), {}, []
        for sorte, champ, colonne, diviseur, objectif, avance in regles[nom]:
            base, realise = fait(reference, champ), fait(courant, champ)
            calcule = round(base / diviseur * objectif) if objectif is not None and diviseur else None
            corrige = getattr(ajuste, colonne) if ajuste else None
            retenu = corrige if corrige is not None else calcule
            habituel = sum(fait(a, champ) for a in anciens) / len(anciens) if anciens else None
            signaux += _signaux(sorte, retenu, realise, avance, base, habituel, corrige is not None)
            valeurs |= {
                f"reference_{sorte}": base,
                f"calcule_{sorte}": calcule,
                f"objectif_{sorte}": retenu,
                f"ajuste_{sorte}": corrige is not None,
                f"realise_{sorte}": realise,
            }
        return VoletPdv(**valeurs, signaux=signaux)

    pdvs = {p.numero: p for p in db.scalars(select(PointDeVente).where(PointDeVente.numero.is_not(None)))}
    lignes = []
    for numero in {n for n, p in pdvs.items() if p.actif} | set(reference) | set(courant) | set(ajustes):
        pdv, connu, ajuste = pdvs.get(numero), reference.get(numero) or courant.get(numero), ajustes.get(numero)
        lignes.append(
            ObjectifPdv(
                numdist=numero,
                nom=pdv.nom if pdv else (connu.nom if connu else None),
                pdv_id=pdv.id if pdv else None,
                localite=pdv.localite if pdv else None,
                satellite=volet("satellite", numero),
                tnt=volet("tnt", numero),
                ajustement=AjustementPdv(motif=ajuste.motif, par=auteurs.get(ajuste.ajuste_par_id), le=ajuste.modifie_le) if ajuste else None,
            )
        )
    lignes.sort(key=lambda l: (-l.satellite.reference_reabo, -l.satellite.reference_recrut, l.nom or ""))
    return ObjectifsPdv(
        mois=premier,
        mois_reference=debut_reference,
        reference_jours_importes=len(couverture(db, debut_reference, fin_reference)),
        reference_jours=fin_reference.day,
        satellite=reseau["satellite"],
        tnt=reseau["tnt"],
        mois_de_comparaison=mois_de_comparaison,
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


@router.put("/{mois}/points-de-vente/{numdist}/objectif")
def ajuster_objectif_pdv(mois: str, numdist: str, donnees: AjustementObjectif, db: Db, acteur: Commercial) -> ObjectifsPdv:
    """Corrige l'objectif d'un point de vente pour ce mois. Une valeur vide garde l'objectif calculé."""
    premier = premier_du_mois(mois)
    valeurs = donnees.model_dump(exclude={"motif"})
    if all(v is None for v in valeurs.values()):
        raise erreur(422, "AJUSTEMENT_VIDE", "Saisissez au moins un objectif, ou revenez au calcul.")
    if not any(p.numdist == numdist for p in objectifs_par_pdv(db, premier).points_de_vente):
        raise erreur(404, "POINT_DE_VENTE_INCONNU", "Ce point de vente n'est ni dans la liste ni dans les rapports de ces deux mois.")
    ligne = db.scalar(
        select(ObjectifPdvAjuste).where(ObjectifPdvAjuste.mois == premier, ObjectifPdvAjuste.numdist == numdist).with_for_update()
    )
    if ligne is None:
        ligne = ObjectifPdvAjuste(mois=premier, numdist=numdist)
        db.add(ligne)
    for colonne, v in valeurs.items():
        setattr(ligne, colonne, v)
    ligne.motif = donnees.motif.strip()
    ligne.ajuste_par_id = acteur.id
    db.flush()
    journaliser(db, acteur, "OBJECTIF_PDV_AJUSTE", ligne, {"mois": premier.isoformat(), "numdist": numdist, **valeurs, "motif": ligne.motif})
    db.commit()
    return objectifs_par_pdv(db, premier)


@router.delete("/{mois}/points-de-vente/{numdist}/objectif")
def revenir_au_calcul(mois: str, numdist: str, db: Db, acteur: Commercial) -> ObjectifsPdv:
    """Retire l'ajustement : le point de vente retrouve son objectif calculé."""
    premier = premier_du_mois(mois)
    ligne = db.scalar(select(ObjectifPdvAjuste).where(ObjectifPdvAjuste.mois == premier, ObjectifPdvAjuste.numdist == numdist))
    if ligne is not None:
        journaliser(db, acteur, "OBJECTIF_PDV_RECALCULE", ligne, {"mois": premier.isoformat(), "numdist": numdist})
        db.delete(ligne)
        db.commit()
    return objectifs_par_pdv(db, premier)
