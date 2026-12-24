import re
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.models import Role

_IDENTIFIANT = re.compile(r"^[a-z0-9][a-z0-9._-]{2,49}$")


def _normaliser_identifiant(v: str) -> str:
    v = v.strip().lower()
    if not _IDENTIFIANT.match(v):
        raise ValueError(
            "L'identifiant doit contenir 3 à 50 caractères : lettres sans accent, chiffres, point, tiret."
        )
    return v


def _nettoyer(v: str) -> str:
    return " ".join(v.split())


def _nettoyer_optionnel(v: str | None) -> str | None:
    v = _nettoyer(v) if v else ""
    return v or None


Identifiant = Annotated[str, AfterValidator(_normaliser_identifiant)]
Nom = Annotated[str, AfterValidator(_nettoyer), Field(min_length=2, max_length=120)]
# La contrainte de longueur vient avant le nettoyage : après lui, une saisie vide vaut None.
Telephone = Annotated[str | None, Field(max_length=30), AfterValidator(_nettoyer_optionnel)]
NouveauMotDePasse = Annotated[str, Field(min_length=8, max_length=128)]


class UtilisateurLu(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    identifiant: str
    nom: str
    telephone: str | None
    role: Role
    # Entrepôt de rattachement d'un compte « suivi entrepôt » ; None = tous les entrepôts.
    entrepot_id: int | None = None
    actif: bool
    doit_changer_mot_de_passe: bool
    derniere_connexion: datetime | None
    cree_le: datetime


class UtilisateurCreation(BaseModel):
    identifiant: Identifiant
    nom: Nom
    telephone: Telephone = None
    role: Role
    entrepot_id: int | None = None


class UtilisateurModification(BaseModel):
    nom: Nom | None = None
    telephone: Telephone = None
    role: Role | None = None
    entrepot_id: int | None = None
    actif: bool | None = None


class UtilisateurAvecMotDePasse(BaseModel):
    """Réponse à une création ou une réinitialisation : le mot de passe n'est montré qu'ici."""

    utilisateur: UtilisateurLu
    mot_de_passe_temporaire: str


class Connexion(BaseModel):
    identifiant: str = Field(max_length=100)
    mot_de_passe: str = Field(max_length=128)


class ChangementMotDePasse(BaseModel):
    ancien: str = Field(max_length=128)
    nouveau: NouveauMotDePasse


def _pin_valide(v: str) -> str:
    if not re.fullmatch(r"\d{4}", v):
        raise ValueError("Le code PIN contient exactement 4 chiffres.")
    if len(set(v)) == 1 or v in ("1234", "4321", "0123"):
        raise ValueError("Ce code est trop facile à deviner. Choisissez-en un autre.")
    return v


class CreationPin(BaseModel):
    """Le mot de passe est redemandé : un téléphone laissé ouvert ne suffit pas à poser un PIN."""

    pin: Annotated[str, AfterValidator(_pin_valide)]
    mot_de_passe: str = Field(max_length=128)
    # Secret déjà détenu par l'appareil, s'il a déjà un PIN : celui-ci est alors remplacé.
    appareil: str | None = Field(default=None, max_length=200)


class AppareilPin(BaseModel):
    appareil: str = Field(min_length=20, max_length=200)


class ConnexionPin(AppareilPin):
    pin: str = Field(max_length=12)


class PinCree(BaseModel):
    appareil: str


class SessionLue(BaseModel):
    jeton_acces: str
    utilisateur: UtilisateurLu


# --- Entrepôts, points de vente, stock -------------------------------------------------

NomLieu = Annotated[str, AfterValidator(_nettoyer), Field(min_length=2, max_length=120)]


def _localite(v: str | None) -> str | None:
    v = _nettoyer(v).upper() if v else ""
    return v or None


Localite = Annotated[str | None, Field(max_length=80), AfterValidator(_localite)]


def _numero_pdv(v: str | None) -> str | None:
    v = "".join(v.split()) if v else ""
    if not v:
        return None
    if not re.fullmatch(r"\d{3,10}", v):
        raise ValueError("Le numéro du point de vente doit contenir 3 à 10 chiffres.")
    return v


NumeroPdv = Annotated[str | None, AfterValidator(_numero_pdv)]


class EntrepotLu(BaseModel):
    id: int
    nom: str
    localite: str | None
    actif: bool
    en_stock: int
    reserves: int
    # Le même stock, type par type : {"SAT": {"en_stock": 80, "reserves": 2}, "TNT": …, "NU": …}
    par_type: dict[str, dict[str, int]] = {}


class EntrepotCreation(BaseModel):
    nom: NomLieu
    localite: Localite = None


class EntrepotModification(BaseModel):
    nom: NomLieu | None = None
    localite: Localite = None
    actif: bool | None = None
    # Corrige à la main le stock de départ ; la situation est alors datée d'aujourd'hui si elle ne l'était pas.
    stock_depart: int | None = Field(default=None, ge=0, le=100_000)


class PdvLu(BaseModel):
    id: int
    numero: str | None
    nom: str
    localite: str | None
    actif: bool
    vad: bool = False
    stock: int  # tout ce que le point de vente détient : décodeurs numérotés + reste du stock de départ
    # Dans `stock`, les décodeurs TNT et nus ; le reste est du satellite.
    stock_tnt: int = 0
    stock_nu: int = 0
    vendus: int
    sans_numero: int = 0  # dans `stock`, la part qui vient du stock de départ
    stock_depart: int = 0
    stock_depart_le: date | None = None


class PdvCreation(BaseModel):
    numero: NumeroPdv = None
    nom: NomLieu
    localite: Localite = None


class PdvModification(BaseModel):
    numero: NumeroPdv = None
    nom: NomLieu | None = None
    localite: Localite = None
    actif: bool | None = None
    vad: bool | None = None
    # Corrige à la main le stock de départ ; la situation est alors datée d'aujourd'hui si elle ne l'était pas.
    stock_depart: int | None = Field(default=None, ge=0, le=100_000)


class PdvLigne(BaseModel):
    numero: str | None
    nom: str
    localite: str | None


class PdvModifie(BaseModel):
    numero: str
    avant: PdvLigne
    apres: PdvLigne


class PdvAnomalie(BaseModel):
    ligne: int
    numero: str | None
    nom: str | None
    motif: str


class PdvImportBilan(BaseModel):
    simulation: bool
    lignes_lues: int
    nouveaux: list[PdvLigne]
    modifies: list[PdvModifie]
    inchanges: int
    anomalies: list[PdvAnomalie]


class EntreeStock(BaseModel):
    """Livraison reçue : on saisit le nombre de décodeurs de chaque type. `quantite` est le satellite."""

    quantite: int = Field(default=0, ge=0, le=100_000)
    quantite_tnt: int = Field(default=0, ge=0, le=100_000)
    quantite_nu: int = Field(default=0, ge=0, le=100_000)
    commentaire: Annotated[str | None, Field(max_length=255), AfterValidator(_nettoyer_optionnel)] = None

    def par_type(self) -> dict[str, int]:
        return {"SAT": self.quantite, "TNT": self.quantite_tnt, "NU": self.quantite_nu}


TypeDecodeur = Literal["SAT", "TNT", "NU"]


class RetraitStock(BaseModel):
    """Correction à la baisse (erreur de saisie, casse, perte). Le motif est obligatoire."""

    quantite: int = Field(ge=1, le=100_000)
    type: TypeDecodeur = "SAT"
    motif: Annotated[str, AfterValidator(_nettoyer), Field(min_length=3, max_length=255)]


class MouvementEntrepotLu(BaseModel):
    id: int
    cree_le: datetime
    type: str
    type_decodeur: str = "SAT"
    quantite: int
    commande_id: int | None
    acteur: str | None
    commentaire: str | None


class LieuCourt(BaseModel):
    id: int
    nom: str


class DecodeurLu(BaseModel):
    id: int
    numero: str
    numero_carte: str | None
    type: str = "SAT"
    etat: str
    entrepot: LieuCourt | None
    pdv: LieuCourt | None
    cree_le: datetime
    modifie_le: datetime
    # Commande validée qui a remis le décodeur au point de vente, et date de cette validation.
    commande_id: int | None = None
    transfere_le: datetime | None = None
    parametre_le: datetime | None = None


class PageDecodeurs(BaseModel):
    total: int
    elements: list[DecodeurLu]


class MouvementLu(BaseModel):
    id: int
    cree_le: datetime
    type: str
    entrepot: str | None
    pdv: str | None
    acteur: str | None
    commentaire: str | None


class Retrait(BaseModel):
    motif: Annotated[str, AfterValidator(_nettoyer), Field(min_length=3, max_length=255)]


# --- Rapport journalier ----------------------------------------------------------------


class PdvInconnu(BaseModel):
    numero: str
    nom: str | None
    lignes: int
    recrutements: int


class ImportRemplace(BaseModel):
    id: int
    nom_fichier: str | None
    importe_le: datetime
    importe_par: str | None = None
    identique: bool


class ImportBilan(BaseModel):
    simulation: bool
    import_id: int | None
    date_debut: date
    date_fin: date
    distributeur: str | None
    lignes: int
    mouvements: dict[str, int]
    recrutements: int
    # Recrutements du tableau TNT, comptés à part : ils ne touchent pas au stock satellite.
    recrutements_tnt: int = 0
    rapproches: int
    # Parmi les ventes expliquées, celles imputées au stock de départ (les autres le sont par numéro).
    sur_stock_depart: int = 0
    avant_stock_depart: int = 0
    # Réabonnements en opérations : {"satellite": {"echeance", "avance", "total"}, "tnt": {...}}
    reabonnements: dict[str, dict[str, int]] = {}
    # Toutes les opérations du rapport : {"MODART": {"satellite": 3, "tnt": 0}, ...}
    operations: dict[str, dict[str, int]] = {}
    # Part des points de vente VAD : {"recrut_sat", "recrut_tnt", "reabo"}
    vad: dict[str, int] = {}
    ecarts: dict[str, int]
    pdvs_inconnus: list[PdvInconnu]
    remplace: ImportRemplace | None
    # Vrai si ce profil peut remplacer un rapport déjà importé (logistique, administrateur).
    remplacement_autorise: bool = True
    # Jours du fichier déjà couverts par un autre rapport : leurs lignes ne sont pas importées.
    jours_ecartes: list[date] = []
    lignes_ecartees: int = 0
    # Toute la période est antérieure au suivi du stock : le rapport peut être importé en historique.
    anterieur_au_suivi: bool = False
    historique: bool = False


class ImportLu(BaseModel):
    id: int
    date_debut: date
    date_fin: date
    distributeur: str | None
    nom_fichier: str | None
    nb_lignes: int
    nb_recrutements: int
    nb_recrutements_tnt: int = 0
    nb_rapproches: int
    nb_sur_stock_depart: int = 0
    nb_avant_stock_depart: int = 0
    reabonnements: dict[str, dict[str, int]] = {}
    operations: dict[str, dict[str, int]] = {}
    # Part des points de vente VAD : {"recrut_sat", "recrut_tnt", "reabo"}
    vad: dict[str, int] = {}
    nb_ecarts: int
    mouvements: dict[str, int] | None
    historique: bool = False
    statut: str
    importe_par: str | None
    importe_le: datetime


class RecrutementLu(BaseModel):
    id: int
    import_id: int
    date_rapport: date
    numdist: str
    nomdist: str | None
    pdv: LieuCourt | None
    numabo: str
    numcarte: str
    article: str | None
    date_vente: datetime | None
    decodeur_id: int | None
    detenteur: str | None
    ecart: str | None
    sur_stock_depart: bool = False
    avant_stock_depart: bool = False
    tnt: bool = False
    echange: bool = False
    traite_le: datetime | None
    traite_par: str | None
    note: str | None


class TraitementEcart(BaseModel):
    note: Annotated[str, AfterValidator(_nettoyer), Field(min_length=3, max_length=255)]


# --- Commandes d'approvisionnement -----------------------------------------------------


class CommandeCreation(BaseModel):
    pdv_id: int
    entrepot_id: int
    # Quantité de chaque type ; `quantite` est le satellite. Il en faut au moins un en tout.
    quantite: int = Field(default=0, ge=0, le=500)
    quantite_tnt: int = Field(default=0, ge=0, le=500)
    quantite_nu: int = Field(default=0, ge=0, le=500)
    commentaire: Annotated[str | None, Field(max_length=255), AfterValidator(_nettoyer_optionnel)] = None

    def par_type(self) -> dict[str, int]:
        return {"SAT": self.quantite, "TNT": self.quantite_tnt, "NU": self.quantite_nu}


class Scan(BaseModel):
    numero: str = Field(max_length=60)
    # « NU » quand on scanne des décodeurs nus : leur numéro ressemble à celui d'un satellite.
    type: Literal["SAT", "NU"] | None = None


class Motif(BaseModel):
    motif: Annotated[str, AfterValidator(_nettoyer), Field(min_length=3, max_length=255)]


class PdvCourt(BaseModel):
    id: int
    numero: str | None
    nom: str
    localite: str | None


class DecodeurScanne(BaseModel):
    id: int
    numero: str
    numero_carte: str | None
    type: str = "SAT"
    scanne_le: datetime
    scanne_par: str | None


class CommandeLue(BaseModel):
    id: int
    statut: str
    quantite: int
    scannes: int
    # Type par type : {"SAT": {"demandes": 20, "scannes": 18}, "TNT": …, "NU": …}
    par_type: dict[str, dict[str, int]] = {}
    pdv: PdvCourt
    entrepot: LieuCourt
    commentaire: str | None
    motif: str | None
    cree_par: str | None
    cree_le: datetime
    prepare_par: str | None
    prepare_le: datetime | None
    cloture_par: str | None
    cloture_le: datetime | None
    # Renseigné seulement sur le détail d'une commande.
    decodeurs: list[DecodeurScanne] | None = None


# --- Tableau de bord -------------------------------------------------------------------


class Seuils(BaseModel):
    # Un point de vente (ou un entrepôt) est en alerte quand son stock est inférieur ou égal au seuil.
    seuil_pdv: int = Field(ge=0, le=1000)
    seuil_entrepot: int = Field(ge=0, le=100000)


class StockGlobal(BaseModel):
    en_entrepot: int
    reserves: int
    chez_pdv: int
    vendus: int
    # Les mêmes stocks, type par type : {"SAT": 181, "TNT": 0, "NU": 0}
    en_entrepot_par_type: dict[str, int] = {}
    chez_pdv_par_type: dict[str, int] = {}


class AFaire(BaseModel):
    commandes_a_preparer: int
    commandes_a_valider: int
    ecarts_a_traiter: int
    dernier_rapport: date | None
    jours_sans_rapport: int


class AlertePdv(BaseModel):
    id: int
    numero: str | None
    nom: str
    localite: str | None
    stock: int
    ventes_periode: int
    commande_en_cours: bool


class AlerteEntrepot(BaseModel):
    id: int
    nom: str
    en_stock: int
    par_type: dict[str, int] = {}
    # Types que l'entrepôt a déjà reçus et dont le stock est au seuil ou en dessous.
    types_bas: list[str] = []


class JourActivite(BaseModel):
    import_id: int
    jour: date
    # Dernier jour du rapport : différent de `jour` pour un rapport hebdomadaire ou mensuel.
    jour_fin: date | None = None
    recrutements: int
    recrutements_tnt: int = 0
    reabonnements: int
    ecarts: int


class ActivitePdv(BaseModel):
    numdist: str
    nom: str | None
    pdv_id: int | None
    recrutements: int
    recrutements_tnt: int = 0
    reabonnements: int
    reabonnements_tnt: int = 0
    # Autres opérations du rapport, satellite et TNT confondus, en opérations.
    modifications: int = 0  # MODART
    prestations: int = 0  # PREST
    echanges: int = 0  # PAYECH
    montant_ttc: float


class TableauDeBord(BaseModel):
    jours: int
    seuils: Seuils
    stock: StockGlobal
    a_faire: AFaire
    pdvs_stock_bas: list[AlertePdv]
    entrepots_stock_bas: list[AlerteEntrepot]
    activite: list[JourActivite]
    meilleurs_pdvs: list[ActivitePdv]


class StockDepartModifie(BaseModel):
    numero: str
    nom: str
    avant: int
    apres: int


class StockDepartBilan(BaseModel):
    simulation: bool
    colonne: str  # en-tête de la colonne lue comme quantité
    date_situation: date
    lignes_lues: int
    retenus: int
    total: int
    modifies: list[StockDepartModifie]  # points de vente dont le stock de départ change
    anomalies: list[PdvAnomalie]


class ParametrageConfirme(BaseModel):
    nombre: int


class NumeroPhoto(BaseModel):
    numero: str
    # Vrai si les lectures successives de la photo ne s'accordent pas sur ce numéro.
    a_verifier: bool


class PerformancePdv(BaseModel):
    numdist: str
    nom: str | None
    pdv_id: int | None
    localite: str | None
    # Satellite (groupe KU) et TNT sont comptés séparément, en abonnés.
    recrutements: int
    recrutements_tnt: int
    reabonnements: int
    reabonnements_tnt: int
    # Autres opérations du rapport, satellite et TNT confondus, en opérations.
    modifications: int = 0  # MODART
    prestations: int = 0  # PREST
    echanges: int = 0  # PAYECH
    # Ce que le point de vente détient aujourd'hui ; None s'il n'est pas dans la liste.
    stock: int | None


class PerformanceJour(BaseModel):
    """L'activité d'un point de vente un jour donné (la date est celle du rapport)."""

    jour: date
    numdist: str
    nom: str | None
    pdv_id: int | None
    recrutements: int
    recrutements_tnt: int
    reabonnements: int
    reabonnements_tnt: int
    # Autres opérations du rapport, satellite et TNT confondus, en opérations.
    modifications: int = 0  # MODART
    prestations: int = 0  # PREST
    echanges: int = 0  # PAYECH


class Performances(BaseModel):
    du: date
    au: date
    # Jours pour lesquels un rapport est importé sur la période : sans rapport, pas de chiffres.
    jours_couverts: list[date]
    recrutements: int
    recrutements_tnt: int
    reabonnements: int
    reabonnements_tnt: int
    # Autres opérations du rapport, satellite et TNT confondus, en opérations.
    modifications: int = 0  # MODART
    prestations: int = 0  # PREST
    echanges: int = 0  # PAYECH
    points_de_vente: list[PerformancePdv]
    par_jour: list[PerformanceJour]


class CorrectionNumero(BaseModel):
    numero: str = Field(min_length=1, max_length=40)


# --- Suivi mensuel ---------------------------------------------------------------------

Objectif = Annotated[int | None, Field(ge=0, le=10_000_000)]


class ChiffresMensuels(BaseModel):
    """Les sept colonnes du suivi mensuel. Dans un objectif, None = pas d'objectif pour cette colonne."""

    echanges: Objectif = None  # PAYECH
    recrut_sat: Objectif = None  # CREAT, groupe KU, tous points de vente
    reabo_sat: Objectif = None  # REAAP + REAAV, groupe KU
    recrut_tnt: Objectif = None
    reabo_tnt: Objectif = None
    recrut_vad: Objectif = None  # CREAT satellite des points de vente VAD
    recrut_vad_tnt: Objectif = None  # CREAT TNT des points de vente VAD
    reabo_vad: Objectif = None  # REAAP + REAAV des points de vente VAD ; affiché, jamais d'objectif


class JourMensuel(BaseModel):
    jour: date
    # None : aucun rapport importé pour ce jour.
    chiffres: ChiffresMensuels | None
    import_id: int | None = None


class RapportMensuel(BaseModel):
    mois: date
    jours: list[JourMensuel]
    jours_importes: int
    objectifs: ChiffresMensuels
    objectifs_definis: bool
    objectifs_par: str | None = None
    objectifs_le: datetime | None = None
    realise: ChiffresMensuels
    # Pour chaque colonne qui a un objectif : ce qui reste et le pourcentage atteint.
    reste: ChiffresMensuels
    pourcentage: dict[str, int]
    points_de_vente_vad: list[str]


class Signalement(BaseModel):
    """Un objectif à revoir. Codes : TROP_BAS, SANS_OBJECTIF, TROP_HAUT, REFERENCE_INHABITUELLE."""

    code: str
    mesure: str  # recrut ou reabo


class AjustementPdv(BaseModel):
    motif: str
    par: str | None
    le: datetime


class AjustementObjectif(BaseModel):
    """Saisie du responsable commercial. Une valeur vide garde l'objectif calculé."""

    recrut_sat: int | None = Field(default=None, ge=0, le=10_000_000)
    reabo_sat: int | None = Field(default=None, ge=0, le=10_000_000)
    recrut_tnt: int | None = Field(default=None, ge=0, le=10_000_000)
    reabo_tnt: int | None = Field(default=None, ge=0, le=10_000_000)
    motif: str = Field(min_length=3, max_length=300)


class VoletPdv(BaseModel):
    """Un point de vente, côté satellite ou côté TNT."""

    # Ce que donne la règle ; objectif_* est ce qui est retenu (l'ajustement s'il y en a un).
    calcule_recrut: int | None = None
    calcule_reabo: int | None = None
    ajuste_recrut: bool = False
    ajuste_reabo: bool = False
    signaux: list[Signalement] = []

    # Réalisé du mois précédent : la base du calcul.
    reference_recrut: int
    reference_reabo: int
    # Objectif du mois = réalisé du mois précédent ÷ diviseur × objectif global du mois.
    objectif_recrut: int | None
    objectif_reabo: int | None
    realise_recrut: int
    realise_reabo: int


class ObjectifPdv(BaseModel):
    numdist: str
    nom: str | None
    pdv_id: int | None
    localite: str | None
    satellite: VoletPdv
    tnt: VoletPdv
    ajustement: AjustementPdv | None = None


class VoletReseau(BaseModel):
    """Les chiffres globaux d'un volet (satellite ou TNT)."""

    # Objectifs globaux du mois ; None tant que le responsable commercial ne les a pas saisis.
    objectif_recrut: int | None
    objectif_reabo: int | None
    # Ce par quoi le réalisé de chaque point de vente est divisé : l'objectif global du mois précédent,
    # comme dans le classeur ; à défaut d'objectif saisi pour ce mois-là, le réalisé de tout le réseau.
    diviseur_recrut: int | None
    diviseur_reabo: int | None
    diviseur_recrut_est_objectif: bool
    diviseur_reabo_est_objectif: bool
    # Réalisé de tout le réseau le mois précédent, points de vente hors liste compris.
    total_reference_recrut: int
    total_reference_reabo: int


class ObjectifsPdv(BaseModel):
    mois: date
    mois_reference: date
    # Couverture du mois de référence par les rapports importés : incomplet, le calcul est faussé.
    reference_jours_importes: int
    reference_jours: int
    satellite: VoletReseau
    tnt: VoletReseau
    # Mois d'avant le mois de référence, assez couverts pour juger si la référence est inhabituelle.
    mois_de_comparaison: list[date] = []
    points_de_vente: list[ObjectifPdv]
