import re
from datetime import date

from fastapi import APIRouter, Form, UploadFile
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.deps import Db, Gestionnaire, Pilote, erreur, journaliser
from app.fichiers import cle_entete, lire_tableau
from app.models import Decodeur, EtatDecodeur, PointDeVente, Role
from app.stock_pdv import StockPdv, stocks_pdv
from app.schemas import (
    StockDepartBilan,
    StockDepartModifie,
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


def _lu(pdv: PointDeVente, stocks: dict[int, StockPdv]) -> PdvLu:
    stock = stocks.get(pdv.id, StockPdv())
    return PdvLu(
        id=pdv.id,
        numero=pdv.numero,
        nom=pdv.nom,
        localite=pdv.localite,
        actif=pdv.actif,
        vad=pdv.vad,
        stock=stock.stock,
        stock_tnt=stock.tnt,
        stock_nu=stock.nu,
        vendus=stock.vendus,
        sans_numero=stock.sans_numero,
        stock_depart=pdv.stock_depart,
        stock_depart_le=pdv.stock_depart_le,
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
def lister(db: Db, _: Pilote) -> list[PdvLu]:
    stocks = stocks_pdv(db)
    pdvs = db.scalars(select(PointDeVente).order_by(PointDeVente.actif.desc(), func.lower(PointDeVente.nom)))
    return [_lu(p, stocks) for p in pdvs]


@router.post("", status_code=201)
def creer(donnees: PdvCreation, db: Db, acteur: Pilote) -> PdvLu:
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
def modifier(pdv_id: int, donnees: PdvModification, db: Db, acteur: Pilote) -> PdvLu:
    pdv = db.get(PointDeVente, pdv_id, with_for_update=True)
    if pdv is None:
        raise erreur(404, "PDV_INTROUVABLE", "Ce point de vente n'existe pas.")
    champs = donnees.model_dump(exclude_unset=True)
    stocks = stocks_pdv(db)

    if "numero" in champs and champs["numero"] != pdv.numero:
        _numero_libre(db, champs["numero"], pdv.id)
        pdv.numero = champs["numero"]
    if champs.get("nom") is not None:
        pdv.nom = champs["nom"]
    if "localite" in champs:
        pdv.localite = champs["localite"]
    if champs.get("actif") is not None and champs["actif"] != pdv.actif:
        if not champs["actif"] and stocks.get(pdv.id, StockPdv()).stock > 0:
            raise erreur(
                409,
                "PDV_NON_VIDE",
                "Ce point de vente détient encore des décodeurs : il ne peut pas être désactivé.",
            )
        pdv.actif = champs["actif"]
    if champs.get("vad") is not None:
        pdv.vad = champs["vad"]
    if champs.get("stock_depart") is not None and champs["stock_depart"] != pdv.stock_depart:
        if acteur.role == Role.COMMERCIAL.value:
            raise erreur(403, "ACCES_REFUSE", "Le stock d'un point de vente est tenu par la logistique.")
        pdv.stock_depart = champs["stock_depart"]
        pdv.stock_depart_le = pdv.stock_depart_le or date.today()

    journaliser(db, acteur, "PDV_MODIFIE", pdv, champs)
    db.commit()
    return _lu(pdv, stocks_pdv(db))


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
    fichier: UploadFile, db: Db, acteur: Pilote, simulation: bool = Form(True)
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


# --- Stock de départ ---------------------------------------------------------------------
# La colonne « G » du fichier de situation est le nombre de décodeurs chez le point de vente ;
# les autres colonnes de chiffres (PAR, SUP…) sont ignorées.
_COL_QUANTITE = ("G", "STOCK", "QUANTITE", "DECODEURS", "NOMBRE")


def _reperer_colonnes_stock(tableau: list[list[str]]) -> tuple[int, int, int, int]:
    """Ligne d'en-tête dans les 20 premières lignes : (ligne, col numéro, col nom, col quantité).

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
        quantite = next((cles.index(c) for c in _COL_QUANTITE if c in cles), None)
        if numero is not None and quantite is not None:
            return index, numero, nom, quantite
    raise erreur(
        400,
        "COLONNES_INTROUVABLES",
        "Colonnes introuvables. Le fichier doit avoir une ligne d'en-tête avec « NO », « DA » et « G » (le stock).",
    )


@router.post("/stock-depart")
async def importer_stock_depart(
    fichier: UploadFile,
    db: Db,
    acteur: Gestionnaire,
    date_situation: date = Form(),
    simulation: bool = Form(True),
) -> StockDepartBilan:
    """Enregistre le stock que chaque point de vente détient à une date. Avec simulation, rien n'est écrit.

    Seuls les points de vente présents dans le fichier sont touchés. Les ventes des rapports déjà
    importés ne sont pas réexaminées : réimportez un rapport pour qu'il soit imputé à ce stock.
    """
    if date_situation > date.today():
        raise erreur(422, "DATE_INVALIDE", "La date de la situation ne peut pas être dans le futur.")

    tableau = await lire_tableau(fichier)
    entete, col_numero, col_nom, col_quantite = _reperer_colonnes_stock(tableau)

    def cellule(ligne: list[str], colonne: int) -> str:
        return " ".join(ligne[colonne].split()) if colonne < len(ligne) else ""

    anomalies: list[PdvAnomalie] = []
    lus: dict[str, tuple[int, str, int]] = {}  # numéro → (ligne, nom, quantité)
    en_double: set[str] = set()
    lignes_lues = 0
    for index in range(entete + 1, len(tableau)):
        ligne = tableau[index]
        numero = "".join(cellule(ligne, col_numero).split())
        nom = cellule(ligne, col_nom)
        if not nom:
            continue  # ligne vide ou ligne de total
        lignes_lues += 1
        no_ligne = index + 1
        brut = cellule(ligne, col_quantite)

        def ecarter(motif: str) -> None:
            anomalies.append(PdvAnomalie(ligne=no_ligne, numero=numero or None, nom=nom, motif=motif))

        if not numero:
            ecarter("Numéro manquant : impossible de savoir de quel point de vente il s'agit.")
        elif not re.fullmatch(r"\d{1,6}", brut or "0"):
            ecarter(f"Quantité illisible (« {brut} ») : un nombre entier est attendu.")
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
            lus[numero] = (no_ligne, nom, int(brut or "0"))

    requete = select(PointDeVente).where(PointDeVente.numero.in_(lus.keys()))
    pdvs = {p.numero: p for p in db.scalars(requete if simulation else requete.with_for_update())}
    for numero in [n for n in lus if n not in pdvs]:
        no_ligne, nom, quantite = lus.pop(numero)
        anomalies.append(
            PdvAnomalie(
                ligne=no_ligne,
                numero=numero,
                nom=nom,
                motif=f"Point de vente absent du système (stock {quantite}). Ajoutez-le puis réimportez.",
            )
        )

    modifies = [
        StockDepartModifie(numero=numero, nom=pdvs[numero].nom, avant=pdvs[numero].stock_depart, apres=quantite)
        for numero, (_, _nom, quantite) in lus.items()
        if pdvs[numero].stock_depart != quantite
    ]
    total = sum(q for _, _, q in lus.values())

    if not simulation:
        if not lus:
            raise erreur(400, "AUCUNE_LIGNE", "Aucune ligne du fichier ne peut être importée.")
        for numero, (_, _nom, quantite) in lus.items():
            pdvs[numero].stock_depart = quantite
            pdvs[numero].stock_depart_le = date_situation
        journaliser(
            db,
            acteur,
            "STOCK_DEPART_IMPORT",
            details={
                "fichier": fichier.filename,
                "date_situation": date_situation.isoformat(),
                "retenus": len(lus),
                "total": total,
                "anomalies": len(anomalies),
            },
        )
        db.commit()

    return StockDepartBilan(
        simulation=simulation,
        colonne=tableau[entete][col_quantite].strip(),
        date_situation=date_situation,
        lignes_lues=lignes_lues,
        retenus=len(lus),
        total=total,
        modifies=modifies,
        anomalies=sorted(anomalies, key=lambda a: a.ligne),
    )
