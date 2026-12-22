import re

from fastapi import APIRouter, Form, UploadFile
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.deps import Db, Gestionnaire, erreur, journaliser
from app.fichiers import cle_entete, lire_tableau
from app.models import Decodeur, EtatDecodeur, PointDeVente
from app.schemas import (
    PdvAnomalie,
    PdvCreation,
    PdvImportBilan,
    PdvLigne,
    PdvLu,
    PdvModification,
    PdvModifie,
)

router = APIRouter(prefix="/api/points-de-vente", tags=["points de vente"])

# Noms de colonnes reconnus dans le fichier importé (comparés sans accents ni casse).
_COL_NUMERO = {"NO", "N°", "NUMERO", "NUMDIST", "NUM", "NUMERO PDV", "NUMERO DA"}
_COL_NOM = {"DA", "NOM", "NOMDIST", "PDV", "POINT DE VENTE", "NOM DA", "NOM PDV"}
_COL_LOCALITE = {"LOCALITE", "VILLE", "ZONE"}


def _stocks(db: Session) -> dict[int, tuple[int, int]]:
    """Par point de vente : (décodeurs détenus, décodeurs vendus)."""
    chez_pdv, vendu = EtatDecodeur.CHEZ_PDV.value, EtatDecodeur.VENDU.value
    lignes = db.execute(
        select(
            Decodeur.pdv_id,
            func.sum(case((Decodeur.etat == chez_pdv, 1), else_=0)),
            func.sum(case((Decodeur.etat == vendu, 1), else_=0)),
        )
        .where(Decodeur.etat.in_([chez_pdv, vendu]), Decodeur.pdv_id.is_not(None))
        .group_by(Decodeur.pdv_id)
    )
    return {pdv_id: (int(stock), int(vendus)) for pdv_id, stock, vendus in lignes}


def _lu(pdv: PointDeVente, stocks: dict[int, tuple[int, int]]) -> PdvLu:
    return PdvLu(
        id=pdv.id,
        numero=pdv.numero,
        nom=pdv.nom,
        localite=pdv.localite,
        actif=pdv.actif,
        stock=stocks.get(pdv.id, (0, 0))[0],
        vendus=stocks.get(pdv.id, (0, 0))[1],
    )


def _numero_libre(db: Session, numero: str | None, sauf_id: int | None = None) -> None:
    if not numero:
        return
    requete = select(PointDeVente).where(PointDeVente.numero == numero)
    if sauf_id is not None:
        requete = requete.where(PointDeVente.id != sauf_id)
    autre = db.scalar(requete)
    if autre is not None:
        raise erreur(409, "NUMERO_DEJA_UTILISE", f"Le numéro {numero} est déjà celui de « {autre.nom} ».")


@router.get("")
def lister(db: Db, _: Gestionnaire) -> list[PdvLu]:
    stocks = _stocks(db)
    pdvs = db.scalars(select(PointDeVente).order_by(PointDeVente.actif.desc(), func.lower(PointDeVente.nom)))
    return [_lu(p, stocks) for p in pdvs]


@router.post("", status_code=201)
def creer(donnees: PdvCreation, db: Db, acteur: Gestionnaire) -> PdvLu:
    _numero_libre(db, donnees.numero)
    pdv = PointDeVente(numero=donnees.numero, nom=donnees.nom, localite=donnees.localite)
    db.add(pdv)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise erreur(409, "NUMERO_DEJA_UTILISE", f"Le numéro {donnees.numero} est déjà utilisé.")
    journaliser(db, acteur, "PDV_CREE", pdv, {"numero": pdv.numero, "nom": pdv.nom})
    db.commit()
    return _lu(pdv, {})


@router.patch("/{pdv_id}")
def modifier(pdv_id: int, donnees: PdvModification, db: Db, acteur: Gestionnaire) -> PdvLu:
    pdv = db.get(PointDeVente, pdv_id, with_for_update=True)
    if pdv is None:
        raise erreur(404, "PDV_INTROUVABLE", "Ce point de vente n'existe pas.")
    champs = donnees.model_dump(exclude_unset=True)
    stocks = _stocks(db)

    if "numero" in champs and champs["numero"] != pdv.numero:
        _numero_libre(db, champs["numero"], pdv.id)
        pdv.numero = champs["numero"]
    if champs.get("nom") is not None:
        pdv.nom = champs["nom"]
    if "localite" in champs:
        pdv.localite = champs["localite"]
    if champs.get("actif") is not None and champs["actif"] != pdv.actif:
        if not champs["actif"] and stocks.get(pdv.id, (0, 0))[0] > 0:
            raise erreur(
                409,
                "PDV_NON_VIDE",
                "Ce point de vente détient encore des décodeurs : il ne peut pas être désactivé.",
            )
        pdv.actif = champs["actif"]

    journaliser(db, acteur, "PDV_MODIFIE", pdv, champs)
    db.commit()
    return _lu(pdv, stocks)


def _reperer_colonnes(tableau: list[list[str]]) -> tuple[int, int, int, int | None]:
    """Cherche la ligne d'en-tête dans les 20 premières lignes : (ligne, col numéro, col nom, col localité)."""
    for index, ligne in enumerate(tableau[:20]):
        cles = [cle_entete(c) for c in ligne]
        numero = next((i for i, c in enumerate(cles) if c in _COL_NUMERO), None)
        nom = next((i for i, c in enumerate(cles) if c in _COL_NOM), None)
        if numero is not None and nom is not None:
            localite = next((i for i, c in enumerate(cles) if c in _COL_LOCALITE), None)
            return index, numero, nom, localite
    raise erreur(
        400,
        "COLONNES_INTROUVABLES",
        "Colonnes introuvables. Le fichier doit avoir une ligne d'en-tête avec « NO », « DA » et « LOCALITE ».",
    )


@router.post("/import")
async def importer(
    fichier: UploadFile, db: Db, acteur: Gestionnaire, simulation: bool = Form(True)
) -> PdvImportBilan:
    """Importe la liste des points de vente. Avec simulation, rien n'est écrit : on renvoie l'aperçu."""
    tableau = await lire_tableau(fichier)
    entete, col_numero, col_nom, col_localite = _reperer_colonnes(tableau)

    def cellule(ligne: list[str], colonne: int | None) -> str:
        return " ".join(ligne[colonne].split()) if colonne is not None and colonne < len(ligne) else ""

    anomalies: list[PdvAnomalie] = []
    lues: dict[str, tuple[int, PdvLigne]] = {}
    en_double: set[str] = set()
    lignes_lues = 0
    for index in range(entete + 1, len(tableau)):
        ligne = tableau[index]
        numero = "".join(cellule(ligne, col_numero).split())
        nom = cellule(ligne, col_nom)
        if not numero and not nom:
            continue  # ligne vide ou ligne de total
        lignes_lues += 1
        no_ligne = index + 1
        localite = cellule(ligne, col_localite).upper() or None
        if not nom:
            anomalies.append(PdvAnomalie(ligne=no_ligne, numero=numero, nom=None, motif="Nom manquant."))
        elif not numero:
            anomalies.append(
                PdvAnomalie(
                    ligne=no_ligne,
                    numero=None,
                    nom=nom,
                    motif="Numéro manquant : à ajouter à la main une fois le numéro connu.",
                )
            )
        elif not re.fullmatch(r"\d{3,10}", numero):
            anomalies.append(
                PdvAnomalie(ligne=no_ligne, numero=numero, nom=nom, motif="Numéro invalide : 3 à 10 chiffres attendus.")
            )
        elif numero in lues or numero in en_double:
            # Deux points de vente ne peuvent pas partager un numéro : aucun des deux n'est importé.
            if numero in lues:
                premiere_ligne, premier = lues.pop(numero)
                en_double.add(numero)
                anomalies.append(
                    PdvAnomalie(
                        ligne=premiere_ligne,
                        numero=numero,
                        nom=premier.nom,
                        motif=f"Numéro en double dans le fichier (aussi ligne {no_ligne}). À corriger puis réimporter.",
                    )
                )
            anomalies.append(
                PdvAnomalie(
                    ligne=no_ligne,
                    numero=numero,
                    nom=nom,
                    motif="Numéro en double dans le fichier. À corriger puis réimporter.",
                )
            )
        else:
            lues[numero] = (no_ligne, PdvLigne(numero=numero, nom=nom[:150], localite=localite))

    requete = select(PointDeVente).where(PointDeVente.numero.in_(lues.keys()))
    existants = {p.numero: p for p in db.scalars(requete if simulation else requete.with_for_update())}

    nouveaux: list[PdvLigne] = []
    modifies: list[PdvModifie] = []
    inchanges = 0
    for numero, (_, lue) in lues.items():
        pdv = existants.get(numero)
        if pdv is None:
            nouveaux.append(lue)
            if not simulation:
                db.add(PointDeVente(numero=numero, nom=lue.nom, localite=lue.localite))
        elif (pdv.nom, pdv.localite) != (lue.nom, lue.localite):
            modifies.append(
                PdvModifie(numero=numero, avant=PdvLigne(numero=numero, nom=pdv.nom, localite=pdv.localite), apres=lue)
            )
            if not simulation:
                pdv.nom, pdv.localite = lue.nom, lue.localite
        else:
            inchanges += 1

    if not simulation:
        journaliser(
            db,
            acteur,
            "PDV_IMPORT",
            details={
                "fichier": fichier.filename,
                "nouveaux": len(nouveaux),
                "modifies": len(modifies),
                "anomalies": len(anomalies),
            },
        )
        db.commit()

    return PdvImportBilan(
        simulation=simulation,
        lignes_lues=lignes_lues,
        nouveaux=nouveaux,
        modifies=modifies,
        inchanges=inchanges,
        anomalies=sorted(anomalies, key=lambda a: a.ligne),
    )
