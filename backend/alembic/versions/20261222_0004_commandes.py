"""Commandes d'approvisionnement et décodeurs scannés

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "commandes",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("pdv_id", sa.Integer, sa.ForeignKey("points_de_vente.id"), nullable=False),
        sa.Column("entrepot_id", sa.Integer, sa.ForeignKey("entrepots.id"), nullable=False),
        sa.Column("quantite", sa.Integer, nullable=False),
        sa.Column("statut", sa.String(12), nullable=False),
        sa.Column("commentaire", sa.String(255)),
        sa.Column("motif", sa.String(255)),
        sa.Column("cree_par_id", sa.Integer, sa.ForeignKey("utilisateurs.id", ondelete="SET NULL")),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("prepare_par_id", sa.Integer, sa.ForeignKey("utilisateurs.id", ondelete="SET NULL")),
        sa.Column("prepare_le", sa.DateTime(timezone=True)),
        sa.Column("cloture_par_id", sa.Integer, sa.ForeignKey("utilisateurs.id", ondelete="SET NULL")),
        sa.Column("cloture_le", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "statut IN ('A_PREPARER', 'PREPAREE', 'VALIDEE', 'REJETEE', 'ANNULEE')", name="ck_commandes_statut"
        ),
        sa.CheckConstraint("quantite > 0", name="ck_commandes_quantite"),
    )
    op.create_index("ix_commandes_pdv_id", "commandes", ["pdv_id"])
    op.create_index("ix_commandes_statut", "commandes", ["statut"])

    op.create_table(
        "commande_decodeurs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("commande_id", sa.Integer, sa.ForeignKey("commandes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("decodeur_id", sa.Integer, sa.ForeignKey("decodeurs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("scanne_par_id", sa.Integer, sa.ForeignKey("utilisateurs.id", ondelete="SET NULL")),
        sa.Column("scanne_le", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("commande_id", "decodeur_id", name="uq_commande_decodeurs"),
    )
    op.create_index("ix_commande_decodeurs_commande_id", "commande_decodeurs", ["commande_id"])
    op.create_index("ix_commande_decodeurs_decodeur_id", "commande_decodeurs", ["decodeur_id"])


def downgrade() -> None:
    op.drop_table("commande_decodeurs")
    op.drop_table("commandes")
