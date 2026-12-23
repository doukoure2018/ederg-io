"""Recrutements TNT comptés à part des recrutements satellite

Revision ID: 0011
Revises: 0010
"""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("recrutements", sa.Column("tnt", sa.Boolean(), nullable=False, server_default="false"))
    op.add_column("imports_rapport", sa.Column("nb_recrutements_tnt", sa.Integer(), nullable=False, server_default="0"))
    # Rapports déjà importés : un recrutement est TNT si ses lignes CREAT sont dans le tableau TNT.
    op.execute(
        """
        UPDATE recrutements r SET tnt = true
        WHERE EXISTS (
            SELECT 1 FROM rapport_lignes l
            WHERE l.import_id = r.import_id AND l.numabo = r.numabo AND l.cmouvmt = 'CREAT'
              AND upper(coalesce(l.groupe, '')) LIKE '%TNT%'
        )
        """
    )
    # Un recrutement TNT sans décodeur connu ne consomme plus le stock de départ et n'est plus un écart.
    op.execute(
        "UPDATE recrutements SET sur_stock_depart = false, ecart = NULL, traite_le = NULL, traite_par_id = NULL "
        "WHERE tnt AND decodeur_id IS NULL"
    )
    op.execute(
        """
        UPDATE imports_rapport i SET
            nb_recrutements_tnt = c.tnt,
            nb_recrutements = c.satellite,
            nb_ecarts = c.ecarts,
            nb_rapproches = c.satellite - c.ecarts_satellite
        FROM (
            SELECT import_id,
                   count(*) FILTER (WHERE tnt) AS tnt,
                   count(*) FILTER (WHERE NOT tnt) AS satellite,
                   count(*) FILTER (WHERE ecart IS NOT NULL) AS ecarts,
                   count(*) FILTER (WHERE ecart IS NOT NULL AND NOT tnt) AS ecarts_satellite
            FROM recrutements GROUP BY import_id
        ) c
        WHERE c.import_id = i.id
        """
    )


def downgrade() -> None:
    op.execute("UPDATE imports_rapport SET nb_recrutements = nb_recrutements + nb_recrutements_tnt")
    op.drop_column("imports_rapport", "nb_recrutements_tnt")
    op.drop_column("recrutements", "tnt")
