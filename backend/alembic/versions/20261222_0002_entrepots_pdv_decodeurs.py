"""Entrepôts, points de vente, décodeurs et journal des mouvements de stock

Revision ID: 0002
Revises: 0001
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "entrepots",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("nom", sa.String(120), nullable=False, unique=True),
        sa.Column("localite", sa.String(80)),
        sa.Column("actif", sa.Boolean, nullable=False, server_default="true"),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "points_de_vente",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("numero", sa.String(20), unique=True),
        sa.Column("nom", sa.String(150), nullable=False),
        sa.Column("localite", sa.String(80)),
        sa.Column("actif", sa.Boolean, nullable=False, server_default="true"),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("modifie_le", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "decodeurs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("numero", sa.String(30), nullable=False, unique=True),
        sa.Column("numero_carte", sa.String(30), unique=True),
        sa.Column("etat", sa.String(20), nullable=False),
        sa.Column("entrepot_id", sa.Integer, sa.ForeignKey("entrepots.id")),
        sa.Column("pdv_id", sa.Integer, sa.ForeignKey("points_de_vente.id")),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("modifie_le", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "etat IN ('EN_ENTREPOT', 'RESERVE', 'CHEZ_PDV', 'VENDU', 'RETIRE')", name="ck_decodeurs_etat"
        ),
    )
    op.create_index("ix_decodeurs_entrepot_etat", "decodeurs", ["entrepot_id", "etat"])
    op.create_index("ix_decodeurs_pdv_etat", "decodeurs", ["pdv_id", "etat"])

    op.create_table(
        "mouvements_stock",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("decodeur_id", sa.Integer, sa.ForeignKey("decodeurs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("type", sa.String(20), nullable=False),
        sa.Column("entrepot_id", sa.Integer, sa.ForeignKey("entrepots.id")),
        sa.Column("pdv_id", sa.Integer, sa.ForeignKey("points_de_vente.id")),
        sa.Column("acteur_id", sa.Integer, sa.ForeignKey("utilisateurs.id", ondelete="SET NULL")),
        sa.Column("commentaire", sa.String(255)),
    )
    op.create_index("ix_mouvements_stock_cree_le", "mouvements_stock", ["cree_le"])
    op.create_index("ix_mouvements_stock_decodeur_id", "mouvements_stock", ["decodeur_id"])


def downgrade() -> None:
    op.drop_table("mouvements_stock")
    op.drop_table("decodeurs")
    op.drop_table("points_de_vente")
    op.drop_table("entrepots")
