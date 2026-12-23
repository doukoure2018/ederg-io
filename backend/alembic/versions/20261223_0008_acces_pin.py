"""Accès par code PIN, lié à un appareil

Revision ID: 0008
Revises: 0007
"""
from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "acces_pin",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("utilisateur_id", sa.Integer, sa.ForeignKey("utilisateurs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("appareil_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("pin_hash", sa.String(255), nullable=False),
        sa.Column("echecs", sa.Integer, nullable=False, server_default="0"),
        sa.Column("appareil", sa.String(255)),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=False),
        sa.Column("dernier_usage", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_acces_pin_utilisateur_id", "acces_pin", ["utilisateur_id"])


def downgrade() -> None:
    op.drop_index("ix_acces_pin_utilisateur_id", table_name="acces_pin")
    op.drop_table("acces_pin")
