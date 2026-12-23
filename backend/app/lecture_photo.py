"""Lecture de numéros de décodeurs écrits en clair sur une photo (SMS, liste sur papier).

La reconnaissance tourne sur ce serveur, avec Tesseract : la photo ne part chez aucun service extérieur.
"""

import io
import re
import shutil
import subprocess
from dataclasses import dataclass

from PIL import Image, ImageFilter, ImageMath, ImageOps

# Un numéro de carte : exactement 14 chiffres, ni plus ni moins. Le reste de la photo est ignoré.
_NUMERO = re.compile(r"(?<!\d)\d{14}(?!\d)")
# Trois lectures de la même photo. Un numéro qui ne sort pas à l'identique des trois est signalé à vérifier.
_PASSES = ((1600, 6), (1600, 11), (1200, 6))


class LectureIndisponible(RuntimeError):
    pass


class PhotoIllisible(ValueError):
    pass


@dataclass
class NumeroLu:
    numero: str
    a_verifier: bool


def _preparer(photo: Image.Image, cote: int) -> bytes:
    image = photo.copy()
    image.thumbnail((cote, cote))
    # Diviser par une version très floue efface le fond (bulle du message, reflets, ombres) et ne laisse
    # que l'encre : sans cela, le bord d'une bulle se lit comme un chiffre.
    fond = image.filter(ImageFilter.GaussianBlur(cote / 40))
    plat = ImageMath.lambda_eval(
        lambda a: a["convert"](a["min"](a["encre"] * 255 / (a["fond"] + 1), 255), "L"), encre=image, fond=fond
    )
    image = ImageOps.autocontrast(plat)
    tampon = io.BytesIO()
    image.save(tampon, "PNG")
    return tampon.getvalue()


def lire_numeros(contenu: bytes) -> list[NumeroLu]:
    if shutil.which("tesseract") is None:
        raise LectureIndisponible
    try:
        photo = ImageOps.exif_transpose(Image.open(io.BytesIO(contenu))).convert("L")
    except Exception as exc:  # fichier qui n'est pas une image, image tronquée ou démesurée
        raise PhotoIllisible from exc

    lectures: list[list[str]] = []
    for cote, mode in _PASSES:
        try:
            sortie = subprocess.run(
                ["tesseract", "stdin", "stdout", "--psm", str(mode), "-c", "tessedit_char_whitelist=0123456789"],
                input=_preparer(photo, cote),
                capture_output=True,
                timeout=30,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise LectureIndisponible from exc
        lectures.append(_NUMERO.findall(sortie.stdout.decode(errors="replace")))

    # Ordre de la photo (première lecture), puis ce que seules les autres lectures ont vu.
    ordre = list(dict.fromkeys(n for lecture in lectures for n in lecture))
    return [NumeroLu(numero=n, a_verifier=not all(n in lecture for lecture in lectures)) for n in ordre]
