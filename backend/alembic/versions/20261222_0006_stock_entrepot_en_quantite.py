"""Stock des entrepôts tenu en quantité, et non plus décodeur par décodeur

Les décodeurs déjà saisis un par un en entrepôt deviennent une quantité ; leurs numéros sont oubliés.
Ceux qui sont réservés pour une commande, chez un point de vente ou vendus sont conservés.

Revision ID: 0006
Revises: 0005
"""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mouvements_entrepot",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=False),
        sa.Column("entrepot_id", sa.Integer, sa.ForeignKey("entrepots.id"), nullable=False),
        sa.Column("type", sa.String(10), nullable=False),
        sa.Column("quantite", sa.Integer, nullable=False),
        sa.Column("commande_id", sa.Integer, sa.ForeignKey("commandes.id", ondelete="SET NULL")),
        sa.Column("acteur_id", sa.Integer, sa.ForeignKey("utilisateurs.id", ondelete="SET NULL")),
        sa.Column("commentaire", sa.String(255)),
        sa.CheckConstraint("type IN ('ENTREE', 'RETRAIT', 'SORTIE')", name="ck_mouvements_entrepot_type"),
        sa.CheckConstraint(
            "(type = 'ENTREE' AND quantite > 0) OR (type <> 'ENTREE' AND quantite < 0)",
            name="ck_mouvements_entrepot_signe",
        ),
    )
    op.create_index("ix_mouvements_entrepot_entrepot_id", "mouvements_entrepot", ["entrepot_id"])

    # Tout ce qui se trouve physiquement dans un entrepôt (disponible ou réservé) devient une quantité.
    op.execute(
        """
        INSERT INTO mouvements_entrepot (cree_le, entrepot_id, type, quantite, commentaire)
        SELECT now(), entrepot_id, 'ENTREE', count(*), 'Reprise du stock saisi par numéro'
        FROM decodeurs
        WHERE etat IN ('EN_ENTREPOT', 'RESERVE') AND entrepot_id IS NOT NULL
        GROUP BY entrepot_id
        """
    )
    op.execute("DELETE FROM decodeurs WHERE etat = 'EN_ENTREPOT'")
    op.drop_constraint("ck_decodeurs_etat", "decodeurs", type_="check")
    op.create_check_constraint("ck_decodeurs_etat", "decodeurs", "etat IN ('RESERVE', 'CHEZ_PDV', 'VENDU', 'RETIRE')")


def downgrade() -> None:
    op.drop_constraint("ck_decodeurs_etat", "decodeurs", type_="check")
    op.create_check_constraint(
        "ck_decodeurs_etat", "decodeurs", "etat IN ('EN_ENTREPOT', 'RESERVE', 'CHEZ_PDV', 'VENDU', 'RETIRE')"
    )
    op.drop_index("ix_mouvements_entrepot_entrepot_id", table_name="mouvements_entrepot")
    op.drop_table("mouvements_entrepot")
