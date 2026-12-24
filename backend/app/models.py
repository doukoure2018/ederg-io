import enum
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import JSON, UniqueConstraint, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def maintenant() -> datetime:
    return datetime.now(timezone.utc)


class Role(str, enum.Enum):
    ADMIN = "ADMIN"
    LOGISTIQUE = "LOGISTIQUE"
    SUIVI_ENTREPOT = "SUIVI_ENTREPOT"
    # Responsable commercial : fixe les objectifs du mois, suit le réseau, importe aussi le rapport.
    COMMERCIAL = "COMMERCIAL"


class Utilisateur(Base):
    __tablename__ = "utilisateurs"
    __table_args__ = (
        CheckConstraint("role IN ('ADMIN', 'LOGISTIQUE', 'SUIVI_ENTREPOT', 'COMMERCIAL')", name="ck_utilisateurs_role"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    identifiant: Mapped[str] = mapped_column(String(50), unique=True)
    nom: Mapped[str] = mapped_column(String(120))
    telephone: Mapped[str | None] = mapped_column(String(30))
    role: Mapped[str] = mapped_column(String(20))
    # Profil « suivi entrepôt » : l'entrepôt où il travaille. Il ne voit et ne prépare que ses commandes.
    # Vide : les commandes de tous les entrepôts.
    entrepot_id: Mapped[int | None] = mapped_column(
        ForeignKey("entrepots.id", name="fk_utilisateurs_entrepot_id", ondelete="SET NULL")
    )
    mot_de_passe_hash: Mapped[str] = mapped_column(String(255))
    actif: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    doit_changer_mot_de_passe: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # Incrémentée à chaque changement de mot de passe : invalide les jetons d'accès déjà émis.
    version_jeton: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    echecs_connexion: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    verrouille_jusqua: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    derniere_connexion: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)
    modifie_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, onupdate=maintenant)
    cree_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"))


class JetonRafraichissement(Base):
    """Session longue : seul le hachage du jeton est conservé, et il change à chaque usage."""

    __tablename__ = "jetons_rafraichissement"

    id: Mapped[int] = mapped_column(primary_key=True)
    utilisateur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id", ondelete="CASCADE"), index=True)
    jeton_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expire_le: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoque_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)
    appareil: Mapped[str | None] = mapped_column(String(255))


class AccesPin(Base):
    """Code PIN d'un compte sur UN appareil.

    Le PIN ne vaut rien seul : il faut aussi le secret que l'appareil a reçu à la création, et dont
    seul le hachage est conservé ici. Après trop de codes faux, l'accès est supprimé.
    """

    __tablename__ = "acces_pin"

    id: Mapped[int] = mapped_column(primary_key=True)
    utilisateur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id", ondelete="CASCADE"), index=True)
    appareil_hash: Mapped[str] = mapped_column(String(64), unique=True)
    pin_hash: Mapped[str] = mapped_column(String(255))
    echecs: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    appareil: Mapped[str | None] = mapped_column(String(255))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)
    dernier_usage: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class JournalAction(Base):
    """Trace des actions sensibles (qui a créé, modifié ou réinitialisé quel compte)."""

    __tablename__ = "journal_actions"

    id: Mapped[int] = mapped_column(primary_key=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, index=True)
    acteur_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(50))
    cible_type: Mapped[str | None] = mapped_column(String(50))
    cible_id: Mapped[int | None] = mapped_column(Integer)
    details: Mapped[dict | None] = mapped_column(JSON)


class Entrepot(Base):
    __tablename__ = "entrepots"

    id: Mapped[int] = mapped_column(primary_key=True)
    nom: Mapped[str] = mapped_column(String(120), unique=True)
    localite: Mapped[str | None] = mapped_column(String(80))
    actif: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)


class PointDeVente(Base):
    """Point de vente (DA). `numero` est le NUMDIST de Canal+ : la clé du rapprochement avec le rapport."""

    __tablename__ = "points_de_vente"
    __table_args__ = (CheckConstraint("stock_depart >= 0", name="ck_points_de_vente_stock_depart"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    numero: Mapped[str | None] = mapped_column(String(20), unique=True)
    nom: Mapped[str] = mapped_column(String(150))
    localite: Mapped[str | None] = mapped_column(String(80))
    actif: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # Point de vente « VAD » : ses recrutements ont leur propre colonne et leur propre objectif dans le suivi mensuel.
    vad: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Décodeurs que le point de vente détenait déjà à la date de la situation, connus en quantité
    # seulement (pas de numéros). Les ventes de cartes inconnues du système les consomment.
    stock_depart: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    stock_depart_le: Mapped[date | None] = mapped_column(Date)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)
    modifie_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, onupdate=maintenant)


class ObjectifMensuel(Base):
    """Objectifs du mois, définis par le responsable commercial. Une ligne par mois ; une colonne vide = pas d'objectif."""

    __tablename__ = "objectifs_mensuels"

    id: Mapped[int] = mapped_column(primary_key=True)
    mois: Mapped[date] = mapped_column(Date, unique=True)  # toujours le 1er du mois
    echanges: Mapped[int | None] = mapped_column(Integer)
    recrut_sat: Mapped[int | None] = mapped_column(Integer)
    reabo_sat: Mapped[int | None] = mapped_column(Integer)
    recrut_tnt: Mapped[int | None] = mapped_column(Integer)
    reabo_tnt: Mapped[int | None] = mapped_column(Integer)
    recrut_vad: Mapped[int | None] = mapped_column(Integer)
    recrut_vad_tnt: Mapped[int | None] = mapped_column(Integer)
    defini_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"))
    modifie_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, onupdate=maintenant)


class ObjectifPdvAjuste(Base):
    """Objectif d'un point de vente corrigé à la main pour un mois. Une colonne vide = l'objectif calculé est gardé."""

    __tablename__ = "objectifs_pdv"
    __table_args__ = (UniqueConstraint("mois", "numdist", name="uq_objectifs_pdv_mois_numdist"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    mois: Mapped[date] = mapped_column(Date)  # toujours le 1er du mois
    numdist: Mapped[str] = mapped_column(String(20))
    recrut_sat: Mapped[int | None] = mapped_column(Integer)
    reabo_sat: Mapped[int | None] = mapped_column(Integer)
    recrut_tnt: Mapped[int | None] = mapped_column(Integer)
    reabo_tnt: Mapped[int | None] = mapped_column(Integer)
    motif: Mapped[str] = mapped_column(String(300))
    ajuste_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"))
    modifie_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, onupdate=maintenant)


class EtatDecodeur(str, enum.Enum):
    """Un décodeur n'est connu par son numéro qu'à partir du scan d'une commande.

    Avant, il fait partie de la quantité en stock de l'entrepôt (voir MouvementEntrepot).
    """

    RESERVE = "RESERVE"  # scanné pour une commande, encore dans l'entrepôt
    CHEZ_PDV = "CHEZ_PDV"
    VENDU = "VENDU"
    RETIRE = "RETIRE"  # sorti du stock d'un point de vente à la main (casse, perte, retour)


class Decodeur(Base):
    __tablename__ = "decodeurs"
    __table_args__ = (
        CheckConstraint(
            "etat IN ('RESERVE', 'CHEZ_PDV', 'VENDU', 'RETIRE')", name="ck_decodeurs_etat"
        ),
        CheckConstraint("type IN ('SAT', 'TNT', 'NU')", name="ck_decodeurs_type"),
        Index("ix_decodeurs_entrepot_etat", "entrepot_id", "etat"),
        Index("ix_decodeurs_pdv_etat", "pdv_id", "etat"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # Numéro lu sur le code-barres au scan de la commande.
    numero: Mapped[str] = mapped_column(String(30), unique=True)
    # Second numéro facultatif : le rapport Canal+ peut désigner le décodeur par l'un ou l'autre.
    numero_carte: Mapped[str | None] = mapped_column(String(30), unique=True)
    # SAT, TNT ou NU (décodeur seul, sorti lors d'un échange) : fixé au scan de la commande.
    type: Mapped[str] = mapped_column(String(3), default="SAT", server_default="SAT")
    etat: Mapped[str] = mapped_column(String(20), default=EtatDecodeur.RESERVE.value)
    entrepot_id: Mapped[int | None] = mapped_column(ForeignKey("entrepots.id"))
    pdv_id: Mapped[int | None] = mapped_column(ForeignKey("points_de_vente.id"))
    # Paramétrage chez Canal+ confirmé : le décodeur quitte la liste « à paramétrer » et n'est plus réexporté.
    parametre_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    parametre_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)
    modifie_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, onupdate=maintenant)


class MouvementStock(Base):
    """Journal en ajout seul : chaque changement de lieu ou d'état d'un décodeur y laisse une ligne."""

    __tablename__ = "mouvements_stock"

    id: Mapped[int] = mapped_column(primary_key=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, index=True)
    decodeur_id: Mapped[int] = mapped_column(ForeignKey("decodeurs.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(20))  # TRANSFERT | VENTE | ANNULATION_VENTE | RETRAIT
    entrepot_id: Mapped[int | None] = mapped_column(ForeignKey("entrepots.id"))
    pdv_id: Mapped[int | None] = mapped_column(ForeignKey("points_de_vente.id"))
    acteur_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"))
    commentaire: Mapped[str | None] = mapped_column(String(255))


class MouvementEntrepot(Base):
    """Stock d'un entrepôt, tenu en quantité. Journal en ajout seul : le stock est la somme des quantités.

    ENTREE (+) : livraison reçue. RETRAIT (-) : correction ou perte, avec motif.
    SORTIE (-) : décodeurs partis chez un point de vente à la validation d'une commande.
    """

    __tablename__ = "mouvements_entrepot"
    __table_args__ = (
        CheckConstraint("type IN ('ENTREE', 'RETRAIT', 'SORTIE')", name="ck_mouvements_entrepot_type"),
        CheckConstraint("type_decodeur IN ('SAT', 'TNT', 'NU')", name="ck_mouvements_entrepot_type_decodeur"),
        CheckConstraint(
            "(type = 'ENTREE' AND quantite > 0) OR (type <> 'ENTREE' AND quantite < 0)",
            name="ck_mouvements_entrepot_signe",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)
    entrepot_id: Mapped[int] = mapped_column(ForeignKey("entrepots.id"), index=True)
    type: Mapped[str] = mapped_column(String(10))
    # Le stock d'un entrepôt est tenu séparément pour chaque type de décodeur.
    type_decodeur: Mapped[str] = mapped_column(String(3), default="SAT", server_default="SAT")
    quantite: Mapped[int] = mapped_column(Integer)
    commande_id: Mapped[int | None] = mapped_column(ForeignKey("commandes.id", ondelete="SET NULL"))
    acteur_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"))
    commentaire: Mapped[str | None] = mapped_column(String(255))


class ImportRapport(Base):
    """Un rapport journalier Canal+ importé. Un seul import ACTIF par période."""

    __tablename__ = "imports_rapport"
    __table_args__ = (
        Index(
            "uq_imports_rapport_periode_active",
            "date_debut",
            "date_fin",
            unique=True,
            postgresql_where=text("statut = 'ACTIF'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    date_debut: Mapped[date] = mapped_column(Date)
    date_fin: Mapped[date] = mapped_column(Date)
    distributeur: Mapped[str | None] = mapped_column(String(20))
    nom_fichier: Mapped[str | None] = mapped_column(String(255))
    empreinte: Mapped[str] = mapped_column(String(64))
    nb_lignes: Mapped[int] = mapped_column(Integer, default=0)
    # Recrutements satellite (groupe KU) : ce sont eux qui sortent un décodeur du stock.
    nb_recrutements: Mapped[int] = mapped_column(Integer, default=0)
    nb_recrutements_tnt: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    nb_rapproches: Mapped[int] = mapped_column(Integer, default=0)
    nb_ecarts: Mapped[int] = mapped_column(Integer, default=0)
    mouvements: Mapped[dict | None] = mapped_column(JSON)  # nombre de lignes par code mouvement
    # Rapport d'avant le suivi du stock (mois passé importé pour les objectifs) : compté, sans effet sur le stock.
    historique: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    statut: Mapped[str] = mapped_column(String(12), default="ACTIF")  # ACTIF | REMPLACE | ANNULE
    importe_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"))
    importe_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)
    cloture_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RapportLigne(Base):
    """Ligne brute du rapport, conservée entière pour pouvoir recalculer ou bâtir d'autres statistiques."""

    __tablename__ = "rapport_lignes"

    id: Mapped[int] = mapped_column(primary_key=True)
    import_id: Mapped[int] = mapped_column(ForeignKey("imports_rapport.id", ondelete="CASCADE"), index=True)
    no_ligne: Mapped[int] = mapped_column(Integer)
    groupe: Mapped[str | None] = mapped_column(String(80))
    numdist: Mapped[str] = mapped_column(String(20), index=True)
    nomdist: Mapped[str | None] = mapped_column(String(150))
    numabo: Mapped[str | None] = mapped_column(String(30))
    date_mouvement: Mapped[datetime | None] = mapped_column(DateTime)
    cmouvmt: Mapped[str] = mapped_column(String(20))
    carticle: Mapped[str | None] = mapped_column(String(30))
    larticle: Mapped[str | None] = mapped_column(String(150))
    montant_ttc: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    numcarte: Mapped[str | None] = mapped_column(String(30))
    donnees: Mapped[dict] = mapped_column(JSON)


class Recrutement(Base):
    """Un nouvel abonné du rapport = un décodeur sorti du réseau. Porte le résultat du rapprochement."""

    __tablename__ = "recrutements"

    id: Mapped[int] = mapped_column(primary_key=True)
    import_id: Mapped[int] = mapped_column(ForeignKey("imports_rapport.id", ondelete="CASCADE"), index=True)
    numdist: Mapped[str] = mapped_column(String(20))
    nomdist: Mapped[str | None] = mapped_column(String(150))
    pdv_id: Mapped[int | None] = mapped_column(ForeignKey("points_de_vente.id"))
    numabo: Mapped[str] = mapped_column(String(30))
    numcarte: Mapped[str] = mapped_column(String(30), index=True)
    article: Mapped[str | None] = mapped_column(String(150))
    date_vente: Mapped[datetime | None] = mapped_column(DateTime)
    decodeur_id: Mapped[int | None] = mapped_column(ForeignKey("decodeurs.id", ondelete="SET NULL"))
    # Vrai si cet import a fait passer le décodeur à VENDU : c'est ce qu'une annulation doit défaire.
    stock_modifie: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Vrai si la carte est inconnue du système mais que le point de vente avait encore du stock de départ :
    # la vente est imputée à ce stock, ce n'est pas un écart.
    sur_stock_depart: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Vente datée d'avant le comptage du stock de départ du point de vente : déjà déduite de ce stock.
    avant_stock_depart: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Recrutement du tableau TNT : compté à part, sans effet sur le stock de départ et sans écart.
    tnt: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Échange de décodeur (PAYECH) : sort un décodeur nu du point de vente. Ce n'est pas un recrutement.
    echange: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    ecart: Mapped[str | None] = mapped_column(String(30), index=True)
    traite_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    traite_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"))
    note: Mapped[str | None] = mapped_column(String(255))


class Commande(Base):
    """Approvisionnement d'un point de vente : créé par la logistique, préparé au scan, puis validé."""

    __tablename__ = "commandes"
    __table_args__ = (
        CheckConstraint(
            "statut IN ('A_PREPARER', 'PREPAREE', 'VALIDEE', 'REJETEE', 'ANNULEE')", name="ck_commandes_statut"
        ),
        CheckConstraint("quantite > 0", name="ck_commandes_quantite"),
        CheckConstraint(
            "quantite_tnt >= 0 AND quantite_nu >= 0 AND quantite_tnt + quantite_nu <= quantite",
            name="ck_commandes_quantites_par_type",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    pdv_id: Mapped[int] = mapped_column(ForeignKey("points_de_vente.id"), index=True)
    entrepot_id: Mapped[int] = mapped_column(ForeignKey("entrepots.id"))
    # `quantite` est le total ; le satellite est ce qui reste une fois ôtés le TNT et le nu.
    quantite: Mapped[int] = mapped_column(Integer)
    quantite_tnt: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    quantite_nu: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    statut: Mapped[str] = mapped_column(String(12), default="A_PREPARER", index=True)

    def demandes(self) -> dict[str, int]:
        """Quantité demandée de chaque type."""
        return {"SAT": self.quantite - self.quantite_tnt - self.quantite_nu, "TNT": self.quantite_tnt, "NU": self.quantite_nu}

    commentaire: Mapped[str | None] = mapped_column(String(255))
    motif: Mapped[str | None] = mapped_column(String(255))  # raison du rejet ou de l'annulation
    cree_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)
    prepare_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"))
    prepare_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cloture_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"))
    cloture_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CommandeDecodeur(Base):
    """Décodeur scanné pour une commande."""

    __tablename__ = "commande_decodeurs"
    __table_args__ = (UniqueConstraint("commande_id", "decodeur_id", name="uq_commande_decodeurs"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    commande_id: Mapped[int] = mapped_column(ForeignKey("commandes.id", ondelete="CASCADE"), index=True)
    decodeur_id: Mapped[int] = mapped_column(ForeignKey("decodeurs.id", ondelete="CASCADE"), index=True)
    scanne_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"))
    scanne_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)


class Parametre(Base):
    """Réglage modifiable depuis l'application (seuils d'alerte)."""

    __tablename__ = "parametres"

    cle: Mapped[str] = mapped_column(String(50), primary_key=True)
    valeur: Mapped[str] = mapped_column(String(255))
