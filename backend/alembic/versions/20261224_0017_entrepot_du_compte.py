"""Entrepôt de rattachement d'un compte « suivi entrepôt »

Revision ID: 0017
Revises: 0016
"""

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Vide = le compte voit les commandes de tous les entrepôts, comme avant.
    op.add_column("utilisateurs", sa.Column("entrepot_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_utilisateurs_entrepot_id", "utilisateurs", "entrepots", ["entrepot_id"], ["id"], ondelete="SET NULL"
    )


def downgrade() -> None:
    op.drop_constraint("fk_utilisateurs_entrepot_id", "utilisateurs", type_="foreignkey")
    op.drop_column("utilisateurs", "entrepot_id")
