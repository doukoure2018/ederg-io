"""Objectifs de recrutements des points de vente, par campagne

Revision ID: 0007
Revises: 0006
"""
from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "campagnes_objectifs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("nom", sa.String(80), nullable=False, unique=True),
        sa.Column("date_debut", sa.Date, nullable=False),
        sa.Column("date_fin", sa.Date, nullable=False),
        sa.Column("nom_fichier", sa.String(255)),
        sa.Column("importe_par_id", sa.Integer, sa.ForeignKey("utilisateurs.id", ondelete="SET NULL")),
        sa.Column("importe_le", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("date_fin >= date_debut", name="ck_campagnes_objectifs_periode"),
    )
    op.create_table(
        "objectifs_pdv",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "campagne_id", sa.Integer, sa.ForeignKey("campagnes_objectifs.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("pdv_id", sa.Integer, sa.ForeignKey("points_de_vente.id", ondelete="CASCADE"), nullable=False),
        sa.Column("objectif", sa.Integer, nullable=False),
        sa.UniqueConstraint("campagne_id", "pdv_id", name="uq_objectifs_pdv_campagne_pdv"),
        sa.CheckConstraint("objectif >= 0", name="ck_objectifs_pdv_positif"),
    )
    op.create_index("ix_objectifs_pdv_campagne_id", "objectifs_pdv", ["campagne_id"])


def downgrade() -> None:
    op.drop_index("ix_objectifs_pdv_campagne_id", table_name="objectifs_pdv")
    op.drop_table("objectifs_pdv")
    op.drop_table("campagnes_objectifs")
