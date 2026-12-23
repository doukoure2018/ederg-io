"""Paramétrage des décodeurs transférés : date de confirmation

Revision ID: 0010
Revises: 0009
"""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("decodeurs", sa.Column("parametre_le", sa.DateTime(timezone=True), nullable=True))
    op.add_column("decodeurs", sa.Column("parametre_par_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "decodeurs_parametre_par_id_fkey", "decodeurs", "utilisateurs", ["parametre_par_id"], ["id"], ondelete="SET NULL"
    )


def downgrade() -> None:
    op.drop_constraint("decodeurs_parametre_par_id_fkey", "decodeurs", type_="foreignkey")
    op.drop_column("decodeurs", "parametre_par_id")
    op.drop_column("decodeurs", "parametre_le")
