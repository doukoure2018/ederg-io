"""Lecture des fichiers déposés par la logistique (Excel ou CSV) en lignes de texte."""

import csv
import io
import re
import unicodedata

from fastapi import UploadFile
from openpyxl import load_workbook

from app.deps import erreur

# Un rapport d'un mois entier pèse une quinzaine de Mo.
TAILLE_MAX = 20 * 1024 * 1024

_SCIENTIFIQUE = re.compile(r"^\d+([.,]\d+)?E\+?\d+$", re.IGNORECASE)
_NUMERO = re.compile(r"^[A-Z0-9]{6,30}$")


def _cellule(valeur) -> str:
    if valeur is None:
        return ""
    # Excel rend 44974 sous la forme 44974.0 : on retrouve l'entier.
    if isinstance(valeur, float) and valeur.is_integer():
        return str(int(valeur))
    return str(valeur).strip()


async def lire_tableau(fichier: UploadFile) -> list[list[str]]:
    nom = (fichier.filename or "").lower()
    contenu = await fichier.read(TAILLE_MAX + 1)
    if len(contenu) > TAILLE_MAX:
        raise erreur(413, "FICHIER_TROP_GROS", "Le fichier dépasse 20 Mo.")
    if not contenu:
        raise erreur(400, "FICHIER_VIDE", "Le fichier est vide.")

    if nom.endswith(".xlsx"):
        try:
            classeur = load_workbook(io.BytesIO(contenu), read_only=True, data_only=True)
            feuille = classeur.worksheets[0]
            return [[_cellule(c) for c in ligne] for ligne in feuille.iter_rows(values_only=True)]
        except Exception:
            raise erreur(400, "FICHIER_ILLISIBLE", "Ce fichier Excel est illisible. Réenregistrez-le au format .xlsx.")
    if nom.endswith((".csv", ".txt")):
        try:
            texte = contenu.decode("utf-8-sig")
        except UnicodeDecodeError:
            texte = contenu.decode("cp1252", errors="replace")
        premiere = next((ligne for ligne in texte.splitlines() if ligne.strip()), "")
        separateur = max(";\t,", key=premiere.count)
        return [[c.strip() for c in ligne] for ligne in csv.reader(io.StringIO(texte), delimiter=separateur)]
    raise erreur(415, "FORMAT_NON_PRIS_EN_CHARGE", "Formats acceptés : .xlsx et .csv.")


def sans_accents(texte: str) -> str:
    decompose = unicodedata.normalize("NFKD", texte)
    return "".join(c for c in decompose if not unicodedata.combining(c))


def cle_entete(texte: str) -> str:
    return " ".join(sans_accents(texte).upper().replace("_", " ").split())


def normaliser_numero(brut: str) -> tuple[str | None, str | None]:
    """Nettoie un numéro de décodeur ou de carte. Retourne (numéro, None) ou (None, motif du refus)."""
    valeur = re.sub(r"[\s\u00a0'’]", "", brut or "").upper()
    if not valeur:
        return None, "Numéro manquant."
    if _SCIENTIFIQUE.match(valeur):
        return None, (
            "Numéro tronqué par Excel (notation scientifique). "
            "Mettez la colonne au format Texte ou Nombre sans décimale, puis recopiez."
        )
    valeur = re.sub(r"[.,]0+$", "", valeur)
    if not _NUMERO.match(valeur):
        return None, "Numéro invalide : 6 à 30 chiffres ou lettres, sans autre signe."
    return valeur, None
