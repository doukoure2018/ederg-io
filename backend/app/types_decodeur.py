"""Les trois types de décodeur suivis en stock, de l'entrepôt au point de vente."""

SAT, TNT, NU = "SAT", "TNT", "NU"
TYPES = (SAT, TNT, NU)
LIBELLE = {SAT: "satellite", TNT: "TNT", NU: "nu"}

# Les cartes des terminaux TNT commencent par 613 ; satellite et nu partagent les séries 244 et 245.
PREFIXE_TNT = "613"


def type_du_numero(numero: str, declare: str | None = None) -> str:
    """Type d'un décodeur scanné. Le TNT se reconnaît à son numéro ; un « nu » doit être annoncé."""
    if numero.startswith(PREFIXE_TNT):
        return TNT
    return NU if declare == NU else SAT
