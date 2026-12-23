"""Objectifs de recrutements des points de vente, suivis par campagne et comparés aux rapports Canal+."""

import re
from datetime import date

from fastapi import APIRouter, Form, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.deps import Db, Gestionnaire, erreur, journaliser
from app.fichiers import cle_entete, lire_tableau
from app.models import CampagneObjectifs, ImportRapport, ObjectifPdv, PointDeVente, Recrutement, Utilisateur, maintenant
from app.routers.points_de_vente import _COL_NOM, _COL_NUMERO
from app.schemas import (
    CampagneDetail,
    CampagneLue,
    ObjectifLigne,
    ObjectifModifie,
    ObjectifsImportBilan,
    PdvAnomalie,
    PdvLigne,
)

router = APIRouter(prefix="/api/objectifs", tags=["objectifs"])

# La colonne « G » du fichier des objectifs est celle qui fait foi ; les autres (PAR, SUP…) sont ignorées.
_COL_OBJECTIF = ("G", "OBJECTIF", "OBJECTIFS", "OBJ")


def _jour_de_vente():
    """Le jour du recrutement ; à défaut d'heure dans le rapport, le premier jour du rapport."""
    return func.coalesce(func.date(Recrutement.date_vente), ImportRapport.date_debut)


def realises(db: Session, debut: date, fin: date) -> dict[int, int]:
    """Par point de vente : recrutements des rapports actifs sur la période, rapprochés ou non."""
    jour = _jour_de_vente()
    return dict(
        db.execute(
            select(Recrutement.pdv_id, func.count())
            .join(ImportRapport, ImportRapport.id == Recrutement.import_id)
            .where(ImportRapport.statut == "ACTIF", Recrutement.pdv_id.is_not(None), jour >= debut, jour <= fin)
            .group_by(Recrutement.pdv_id)
        ).all()
    )


def _rapports_jusquau(db: Session, debut: date, fin: date) -> date | None:
    dernier = db.scalar(
        select(func.max(ImportRapport.date_fin)).where(
            ImportRapport.statut == "ACTIF", ImportRapport.date_fin >= debut, ImportRapport.date_debut <= fin
        )
    )
    return min(dernier, fin) if dernier else None


def _lignes(db: Session, campagne: CampagneObjectifs) -> list[ObjectifLigne]:
    faits = realises(db, campagne.date_debut, campagne.date_fin)
    lignes = db.execute(
        select(ObjectifPdv.objectif, PointDeVente)
        .join(PointDeVente, PointDeVente.id == ObjectifPdv.pdv_id)
        .where(ObjectifPdv.campagne_id == campagne.id)
    ).all()
    resultat = [
        ObjectifLigne(
            pdv_id=p.id, numero=p.numero, nom=p.nom, localite=p.localite, objectif=objectif, realise=faits.get(p.id, 0)
        )
        for objectif, p in lignes
    ]
    return sorted(resultat, key=lambda l: (-l.objectif, -l.realise, l.nom.upper()))


def _lue(db: Session, campagne: CampagneObjectifs, lignes: list[ObjectifLigne]) -> dict:
    importe_par = db.scalar(select(Utilisateur.nom).where(Utilisateur.id == campagne.importe_par_id))
    return dict(
        id=campagne.id,
        nom=campagne.nom,
        date_debut=campagne.date_debut,
        date_fin=campagne.date_fin,
        nom_fichier=campagne.nom_fichier,
        importe_par=importe_par,
        importe_le=campagne.importe_le,
        nb_pdv=sum(1 for l in lignes if l.objectif > 0),
        objectif=sum(l.objectif for l in lignes),
        realise=sum(l.realise for l in lignes),
        rapports_jusquau=_rapports_jusquau(db, campagne.date_debut, campagne.date_fin),
    )


def _campagne(db: Session, campagne_id: int) -> CampagneObjectifs:
    campagne = db.get(CampagneObjectifs, campagne_id)
    if campagne is None:
        raise erreur(404, "CAMPAGNE_INTROUVABLE", "Cette campagne d'objectifs n'existe pas.")
    return campagne


@router.get("")
def lister(db: Db, _: Gestionnaire) -> list[CampagneLue]:
    campagnes = db.scalars(select(CampagneObjectifs).order_by(CampagneObjectifs.date_debut.desc(), CampagneObjectifs.id.desc()))
    return [CampagneLue(**_lue(db, c, _lignes(db, c))) for c in campagnes]


@router.get("/{campagne_id}")
def detail(campagne_id: int, db: Db, _: Gestionnaire) -> CampagneDetail:
    campagne = _campagne(db, campagne_id)
    lignes = _lignes(db, campagne)
    return CampagneDetail(**_lue(db, campagne, lignes), lignes=lignes)


@router.delete("/{campagne_id}", status_code=204)
def supprimer(campagne_id: int, db: Db, acteur: Gestionnaire) -> None:
    campagne = _campagne(db, campagne_id)
    journaliser(db, acteur, "OBJECTIFS_SUPPRESSION", details={"campagne": campagne.nom})
    db.delete(campagne)
    db.commit()


def _reperer_colonnes(tableau: list[list[str]]) -> tuple[int, int, int, int]:
    """Ligne d'en-tête dans les 20 premières lignes : (ligne, col numéro, col nom, col objectif).

    Le fichier a souvent deux colonnes « NO » : un rang de 1 à n, puis le numéro du point de vente.
    Le numéro est la colonne « NO » la plus proche du nom, à sa gauche.
    """
    for index, ligne in enumerate(tableau[:20]):
        cles = [cle_entete(c) for c in ligne]
        nom = next((i for i, c in enumerate(cles) if c in _COL_NOM), None)
        if nom is None:
            continue
        numeros = [i for i, c in enumerate(cles) if c in _COL_NUMERO]
        avant = [i for i in numeros if i < nom]
        numero = avant[-1] if avant else (numeros[0] if numeros else None)
        objectif = next((cles.index(c) for c in _COL_OBJECTIF if c in cles), None)
        if numero is not None and objectif is not None:
            return index, numero, nom, objectif
    raise erreur(
        400,
        "COLONNES_INTROUVABLES",
        "Colonnes introuvables. Le fichier doit avoir une ligne d'en-tête avec « NO », « DA » et « G » (l'objectif).",
    )


@router.post("/import")
async def importer(
    fichier: UploadFile,
    db: Db,
    acteur: Gestionnaire,
    nom: str = Form(),
    date_debut: date = Form(),
    date_fin: date = Form(),
    simulation: bool = Form(True),
) -> ObjectifsImportBilan:
    """Importe les objectifs d'une campagne. Avec simulation, rien n'est écrit : on renvoie l'aperçu.

    Une campagne du même nom est remplacée : ses dates et ses objectifs deviennent ceux de cet import.
    """
    nom = " ".join(nom.split())
    if not 2 <= len(nom) <= 80:
        raise erreur(422, "NOM_INVALIDE", "Donnez un nom à la campagne (2 à 80 caractères).")
    if date_fin < date_debut:
        raise erreur(422, "PERIODE_INVALIDE", "La date de fin est avant la date de début.")
    if (date_fin - date_debut).days > 366:
        raise erreur(422, "PERIODE_INVALIDE", "Une campagne dure un an au plus.")

    tableau = await lire_tableau(fichier)
    entete, col_numero, col_nom, col_objectif = _reperer_colonnes(tableau)

    def cellule(ligne: list[str], colonne: int) -> str:
        return " ".join(ligne[colonne].split()) if colonne < len(ligne) else ""

    anomalies: list[PdvAnomalie] = []
    lus: dict[str, tuple[int, str, int]] = {}  # numéro → (ligne, nom, objectif)
    en_double: set[str] = set()
    lignes_lues = 0
    for index in range(entete + 1, len(tableau)):
        ligne = tableau[index]
        numero = "".join(cellule(ligne, col_numero).split())
        nom_pdv = cellule(ligne, col_nom)
        if not nom_pdv:
            continue  # ligne vide ou ligne de total
        lignes_lues += 1
        no_ligne = index + 1
        brut = cellule(ligne, col_objectif)

        def ecarter(motif: str) -> None:
            anomalies.append(PdvAnomalie(ligne=no_ligne, numero=numero or None, nom=nom_pdv, motif=motif))

        if not numero:
            ecarter("Numéro manquant : impossible de savoir de quel point de vente il s'agit.")
        elif not re.fullmatch(r"\d{1,6}", brut or "0"):
            ecarter(f"Objectif illisible (« {brut} ») : un nombre entier est attendu.")
        elif numero in lus or numero in en_double:
            if numero in lus:
                premiere_ligne, premier_nom, _ = lus.pop(numero)
                en_double.add(numero)
                anomalies.append(
                    PdvAnomalie(
                        ligne=premiere_ligne,
                        numero=numero,
                        nom=premier_nom,
                        motif=f"Numéro en double dans le fichier (aussi ligne {no_ligne}).",
                    )
                )
            ecarter("Numéro en double dans le fichier.")
        else:
            lus[numero] = (no_ligne, nom_pdv, int(brut or "0"))

    pdvs = {p.numero: p for p in db.scalars(select(PointDeVente).where(PointDeVente.numero.in_(lus.keys())))}
    for numero in [n for n in lus if n not in pdvs]:
        no_ligne, nom_pdv, objectif = lus.pop(numero)
        anomalies.append(
            PdvAnomalie(
                ligne=no_ligne,
                numero=numero,
                nom=nom_pdv,
                motif=f"Point de vente absent du système (objectif {objectif}). Ajoutez-le puis réimportez.",
            )
        )

    requete = select(CampagneObjectifs).where(func.lower(CampagneObjectifs.nom) == nom.lower())
    campagne = db.scalar(requete if simulation else requete.with_for_update())
    remplace = campagne is not None
    anciens: dict[int, ObjectifPdv] = {}
    if campagne is not None:
        anciens = {o.pdv_id: o for o in db.scalars(select(ObjectifPdv).where(ObjectifPdv.campagne_id == campagne.id))}

    modifies: list[ObjectifModifie] = []
    gardes: set[int] = set()
    for numero, (_, _nom, objectif) in lus.items():
        pdv = pdvs[numero]
        gardes.add(pdv.id)
        ancien = anciens.get(pdv.id)
        if ancien is not None and ancien.objectif != objectif:
            modifies.append(ObjectifModifie(numero=numero, nom=pdv.nom, avant=ancien.objectif, apres=objectif))
    retires_ids = [pdv_id for pdv_id in anciens if pdv_id not in gardes]
    retires = [
        PdvLigne(numero=p.numero, nom=p.nom, localite=p.localite)
        for p in db.scalars(select(PointDeVente).where(PointDeVente.id.in_(retires_ids)).order_by(PointDeVente.nom))
    ]

    if not simulation:
        if not lus:
            raise erreur(400, "AUCUN_OBJECTIF", "Aucune ligne du fichier ne peut être importée.")
        if campagne is None:
            campagne = CampagneObjectifs(nom=nom)
            db.add(campagne)
        campagne.nom = nom
        campagne.date_debut, campagne.date_fin = date_debut, date_fin
        campagne.nom_fichier = (fichier.filename or "")[:255] or None
        campagne.importe_par_id, campagne.importe_le = acteur.id, maintenant()
        db.flush()
        for pdv_id in retires_ids:
            db.delete(anciens[pdv_id])
        for numero, (_, _nom, objectif) in lus.items():
            pdv_id = pdvs[numero].id
            if pdv_id in anciens:
                anciens[pdv_id].objectif = objectif
            else:
                db.add(ObjectifPdv(campagne_id=campagne.id, pdv_id=pdv_id, objectif=objectif))
        journaliser(
            db,
            acteur,
            "OBJECTIFS_IMPORT",
            details={
                "campagne": nom,
                "fichier": fichier.filename,
                "retenus": len(lus),
                "objectif_total": sum(o for _, _, o in lus.values()),
                "anomalies": len(anomalies),
                "remplace": remplace,
            },
        )
        db.commit()

    return ObjectifsImportBilan(
        simulation=simulation,
        campagne_id=campagne.id if campagne is not None else None,
        remplace=remplace,
        colonne=tableau[entete][col_objectif].strip(),
        lignes_lues=lignes_lues,
        retenus=len(lus),
        objectif_total=sum(o for _, _, o in lus.values()),
        modifies=modifies,
        retires=retires,
        anomalies=sorted(anomalies, key=lambda a: a.ligne),
    )
