"""Les deux points de vente VAD : VAD KAKANDE et VAD EDERG - BTL

Revision ID: 0014
Revises: 0013
"""

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE points_de_vente SET vad = true WHERE numero IN ('85782', '86158')")


def downgrade() -> None:
    op.execute("UPDATE points_de_vente SET vad = false WHERE numero = '85782'")
