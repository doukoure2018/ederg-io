"""Lecture du « Rapport d'Activité Distributeur Détaillé » envoyé chaque matin par Canal+.

Forme du fichier : une ligne de titre portant la période, puis un ou plusieurs groupes
(« Groupe 1 - KU… », « Groupe 7 - … TNT »), chacun avec sa propre ligne d'en-tête.
Rien n'est supposé sur la position des lignes : on les reconnaît à leur contenu.
"""

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from app.deps import erreur
from app.fichiers import cle_entete

COLONNES_REQUISES = ("NUMDIST", "NOMDIST", "NUMABO", "DATE", "CMOUVMT", "CARTICLE", "LARTICLE", "NUMCARTE")
CODE_RECRUTEMENT = "CREAT"
CODE_ECHANGE = "PAYECH"


def est_tnt(groupe: str | None) -> bool:
    """Le titre du tableau dans le rapport : « Groupe 7 - RECEPTION PAR TNT »."""
    return "TNT" in (groupe or "").upper()

_PERIODE = re.compile(r"du\s+(\d{2}/\d{2}/\d{4})\s+au\s+(\d{2}/\d{2}/\d{4})", re.IGNORECASE)
_SCIENTIFIQUE = re.compile(r"^\d+([.,]\d+)?E\+?\d+$", re.IGNORECASE)
_FORMATS_DATE = ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d")


@dataclass
class LigneRapport:
    no_ligne: int
    groupe: str | None
    numdist: str
    nomdist: str | None
    numabo: str
    date_mouvement: datetime | None
    cmouvmt: str
    carticle: str
    larticle: str
    montant_ttc: Decimal | None
    numcarte: str
    donnees: dict[str, str]

    @property
    def tnt(self) -> bool:
        """Vrai pour une ligne du tableau « réception par TNT » (le second tableau du rapport)."""
        return est_tnt(self.groupe) or self.donnees.get("GROUPE", "").upper() == "TNT"


@dataclass
class Recrue:
    numdist: str
    nomdist: str | None
    numabo: str
    numcarte: str
    article: str | None = None
    date_vente: datetime | None = None
    # Recrutement TNT : compté à part, il ne touche pas au stock des décodeurs satellite.
    tnt: bool = False
    # Échange de décodeur (PAYECH) : un décodeur nu sort du point de vente. Ce n'est pas un recrutement.
    echange: bool = False


@dataclass
class RapportLu:
    date_debut: date
    date_fin: date
    distributeur: str | None
    lignes: list[LigneRapport]
    recrues: list[Recrue] = field(default_factory=list)

    @property
    def mouvements(self) -> dict[str, int]:
        return dict(Counter(ligne.cmouvmt for ligne in self.lignes).most_common())


def _date(texte: str) -> datetime | None:
    for forme in _FORMATS_DATE:
        try:
            return datetime.strptime(texte, forme)
        except ValueError:
            continue
    return None


def _montant(texte: str) -> Decimal | None:
    try:
        return Decimal(texte.replace("\u00a0", "").replace(" ", "").replace(",", ".")) if texte else None
    except InvalidOperation:
        return None


def _numero(texte: str) -> str:
    return re.sub(r"[.,]0+$", "", re.sub(r"[\s\u00a0]", "", texte))


def analyser(tableau: list[list[str]]) -> RapportLu:
    periode = None
    colonnes: dict[str, int] | None = None
    groupe: str | None = None
    lignes: list[LigneRapport] = []
    tronques: list[str] = []

    for index, cellules in enumerate(tableau):
        premiere = cellules[0].strip() if cellules else ""
        if not premiere:
            continue
        if periode is None and (trouve := _PERIODE.search(premiere)):
            periode = tuple(datetime.strptime(d, "%d/%m/%Y").date() for d in trouve.groups())
            continue
        if cle_entete(premiere) == "DISTPRINC":
            colonnes = {cle_entete(c).replace(" ", "_"): i for i, c in enumerate(cellules) if c.strip()}
            manquantes = [c for c in COLONNES_REQUISES if c not in colonnes]
            if manquantes:
                raise erreur(
                    400,
                    "COLONNES_MANQUANTES",
                    f"Ce fichier n'est pas le rapport attendu : colonne(s) absente(s) {', '.join(manquantes)}.",
                )
            continue
        if premiere.upper().startswith("GROUPE"):
            groupe = " ".join(premiere.split())[:80]
            continue
        if colonnes is None or not premiere.isdigit():
            continue

        def valeur(nom: str) -> str:
            position = colonnes.get(nom)
            return cellules[position].strip() if position is not None and position < len(cellules) else ""

        numcarte = _numero(valeur("NUMCARTE"))
        if _SCIENTIFIQUE.match(numcarte):
            tronques.append(numcarte)
        lignes.append(
            LigneRapport(
                no_ligne=index + 1,
                groupe=groupe,
                numdist=_numero(valeur("NUMDIST")),
                nomdist=" ".join(valeur("NOMDIST").split())[:150] or None,
                numabo=_numero(valeur("NUMABO")),
                date_mouvement=_date(valeur("DATE")),
                cmouvmt=valeur("CMOUVMT").upper()[:20],
                carticle=valeur("CARTICLE")[:30],
                larticle=" ".join(valeur("LARTICLE").split())[:150],
                montant_ttc=_montant(valeur("MONTANT_TTC")),
                numcarte=numcarte[:30],
                donnees={nom: cellules[i].strip() for nom, i in colonnes.items() if i < len(cellules) and cellules[i].strip()},
            )
        )

    if colonnes is None:
        raise erreur(
            400,
            "RAPPORT_NON_RECONNU",
            "Ce fichier n'est pas le rapport d'activité détaillé de Canal+ : ligne d'en-tête « DISTPRINC » introuvable.",
        )
    if not lignes:
        raise erreur(400, "RAPPORT_VIDE", "Le rapport ne contient aucune ligne d'activité.")
    if tronques:
        raise erreur(
            400,
            "NUMEROS_TRONQUES",
            f"{len(tronques)} numéro(s) de carte sont tronqués (ex. {tronques[0]}) : ce fichier a été ouvert puis "
            "réenregistré avec Excel. Importez le fichier d'origine reçu de Canal+, sans le modifier.",
        )

    if periode is None:
        jours = [ligne.date_mouvement.date() for ligne in lignes if ligne.date_mouvement]
        if not jours:
            raise erreur(400, "PERIODE_INTROUVABLE", "Impossible de déterminer la période du rapport.")
        periode = (min(jours), max(jours))
    if periode[1] < periode[0]:
        raise erreur(400, "PERIODE_INVALIDE", "La période du rapport est incohérente.")

    distributeurs = Counter(ligne.donnees.get("DISTPRINC") for ligne in lignes)
    rapport = RapportLu(
        date_debut=periode[0], date_fin=periode[1], distributeur=distributeurs.most_common(1)[0][0], lignes=lignes
    )
    rapport.recrues = _recrues(lignes)
    return rapport


def jour_de(ligne: LigneRapport, debut: date, fin: date) -> date:
    """Le jour d'une ligne : celui de l'opération, borné à la période du rapport ; sans heure, le premier jour."""
    jour = ligne.date_mouvement.date() if ligne.date_mouvement else debut
    return min(max(jour, debut), fin)


def sans_les_jours(rapport: RapportLu, exclus: set[date], debut: date, fin: date) -> RapportLu:
    """Le même rapport, réduit à la période donnée et privé des lignes des jours déjà importés par ailleurs."""
    lignes = [l for l in rapport.lignes if jour_de(l, rapport.date_debut, rapport.date_fin) not in exclus]
    reduit = RapportLu(date_debut=debut, date_fin=fin, distributeur=rapport.distributeur, lignes=lignes)
    reduit.recrues = _recrues(lignes)
    return reduit


def _recrues(lignes: list[LigneRapport]) -> list[Recrue]:
    """Un recrutement = les lignes CREAT d'un même abonné pour une même carte (offre, taxe, terminal)."""
    recrues: dict[tuple[str, str, bool], Recrue] = {}
    for ligne in lignes:
        if ligne.cmouvmt not in (CODE_RECRUTEMENT, CODE_ECHANGE):
            continue
        echange = ligne.cmouvmt == CODE_ECHANGE
        recrue = recrues.setdefault(
            (ligne.numabo, ligne.numcarte, echange),
            Recrue(
                numdist=ligne.numdist, nomdist=ligne.nomdist, numabo=ligne.numabo, numcarte=ligne.numcarte, tnt=ligne.tnt,
                echange=echange,
            ),
        )
        if ligne.date_mouvement and (recrue.date_vente is None or ligne.date_mouvement < recrue.date_vente):
            recrue.date_vente = ligne.date_mouvement
        # La ligne du terminal donne le modèle du décodeur ; elle ne sert qu'à l'affichage.
        if "TERMINAL" in ligne.larticle.upper() or ((recrue.tnt or echange) and recrue.article is None and ligne.larticle):
            recrue.article = ligne.larticle
    return list(recrues.values())
