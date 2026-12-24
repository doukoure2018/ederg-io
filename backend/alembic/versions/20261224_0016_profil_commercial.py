"""Profil responsable commercial, rapports d'historique

Revision ID: 0016
Revises: 0015
"""

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

ANCIENS = "role IN ('ADMIN', 'LOGISTIQUE', 'SUIVI_ENTREPOT')"
NOUVEAUX = "role IN ('ADMIN', 'LOGISTIQUE', 'SUIVI_ENTREPOT', 'COMMERCIAL')"


def upgrade() -> None:
    op.drop_constraint("ck_utilisateurs_role", "utilisateurs", type_="check")
    op.create_check_constraint("ck_utilisateurs_role", "utilisateurs", NOUVEAUX)
    # Rapport d'une période antérieure au suivi du stock : compté dans les statistiques, sans effet sur le stock.
    op.add_column("imports_rapport", sa.Column("historique", sa.Boolean(), nullable=False, server_default="false"))


def downgrade() -> None:
    op.drop_column("imports_rapport", "historique")
    # Un compte commercial ne peut pas exister sous l'ancienne contrainte : il redevient logistique, désactivé.
    op.execute("UPDATE utilisateurs SET role = 'LOGISTIQUE', actif = false WHERE role = 'COMMERCIAL'")
    op.drop_constraint("ck_utilisateurs_role", "utilisateurs", type_="check")
    op.create_check_constraint("ck_utilisateurs_role", "utilisateurs", ANCIENS)
