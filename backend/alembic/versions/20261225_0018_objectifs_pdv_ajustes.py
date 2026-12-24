"""Objectif d'un point de vente ajusté à la main par le responsable commercial

Revision ID: 0018
Revises: 0017
"""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Une colonne vide = l'objectif calculé est gardé pour cette mesure.
    op.create_table(
        "objectifs_pdv",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("mois", sa.Date(), nullable=False),
        sa.Column("numdist", sa.String(20), nullable=False),
        sa.Column("recrut_sat", sa.Integer(), nullable=True),
        sa.Column("reabo_sat", sa.Integer(), nullable=True),
        sa.Column("recrut_tnt", sa.Integer(), nullable=True),
        sa.Column("reabo_tnt", sa.Integer(), nullable=True),
        sa.Column("motif", sa.String(300), nullable=False),
        sa.Column("ajuste_par_id", sa.Integer(), sa.ForeignKey("utilisateurs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("modifie_le", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("mois", "numdist", name="uq_objectifs_pdv_mois_numdist"),
    )


def downgrade() -> None:
    op.drop_table("objectifs_pdv")
