"""Réglages modifiables (seuils d'alerte de stock)

Revision ID: 0005
Revises: 0004
"""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "parametres",
        sa.Column("cle", sa.String(50), primary_key=True),
        sa.Column("valeur", sa.String(255), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("parametres")
