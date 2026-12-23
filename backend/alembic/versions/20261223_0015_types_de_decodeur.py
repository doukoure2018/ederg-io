"""Stock par type de décodeur : satellite, TNT, nu

Revision ID: 0015
Revises: 0014
"""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Tout l'existant est du satellite : c'est la valeur par défaut des nouvelles colonnes.
    op.add_column("mouvements_entrepot", sa.Column("type_decodeur", sa.String(3), nullable=False, server_default="SAT"))
    op.create_check_constraint(
        "ck_mouvements_entrepot_type_decodeur", "mouvements_entrepot", "type_decodeur IN ('SAT', 'TNT', 'NU')"
    )
    op.add_column("decodeurs", sa.Column("type", sa.String(3), nullable=False, server_default="SAT"))
    op.create_check_constraint("ck_decodeurs_type", "decodeurs", "type IN ('SAT', 'TNT', 'NU')")
    op.add_column("commandes", sa.Column("quantite_tnt", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("commandes", sa.Column("quantite_nu", sa.Integer(), nullable=False, server_default="0"))
    op.create_check_constraint(
        "ck_commandes_quantites_par_type",
        "commandes",
        "quantite_tnt >= 0 AND quantite_nu >= 0 AND quantite_tnt + quantite_nu <= quantite",
    )
    op.add_column("recrutements", sa.Column("echange", sa.Boolean(), nullable=False, server_default="false"))


def downgrade() -> None:
    op.drop_column("recrutements", "echange")
    op.drop_constraint("ck_commandes_quantites_par_type", "commandes", type_="check")
    op.drop_column("commandes", "quantite_nu")
    op.drop_column("commandes", "quantite_tnt")
    op.drop_constraint("ck_decodeurs_type", "decodeurs", type_="check")
    op.drop_column("decodeurs", "type")
    op.drop_constraint("ck_mouvements_entrepot_type_decodeur", "mouvements_entrepot", type_="check")
    op.drop_column("mouvements_entrepot", "type_decodeur")
