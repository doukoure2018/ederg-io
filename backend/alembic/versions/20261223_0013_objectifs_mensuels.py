"""Objectifs mensuels et points de vente VAD

Revision ID: 0013
Revises: 0012
"""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

COLONNES = ("echanges", "recrut_sat", "reabo_sat", "recrut_tnt", "reabo_tnt", "recrut_vad", "recrut_vad_tnt")


def upgrade() -> None:
    op.add_column("points_de_vente", sa.Column("vad", sa.Boolean(), nullable=False, server_default="false"))
    # Le point de vente suivi dans la colonne « recrut vad » du tableau mensuel.
    op.execute("UPDATE points_de_vente SET vad = true WHERE numero = '86158'")
    op.create_table(
        "objectifs_mensuels",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("mois", sa.Date(), nullable=False, unique=True),
        *(sa.Column(c, sa.Integer(), nullable=True) for c in COLONNES),
        sa.Column("defini_par_id", sa.Integer(), sa.ForeignKey("utilisateurs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("modifie_le", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("objectifs_mensuels")
    op.drop_column("points_de_vente", "vad")
