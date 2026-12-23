"""Stock de départ des points de vente, en quantité ; retrait des objectifs

Le fichier « ACTE 2 » donnait le stock détenu par chaque point de vente, pas des objectifs :
les tables d'objectifs (restées vides) sont retirées.

Revision ID: 0009
Revises: 0008
"""
from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_index("ix_objectifs_pdv_campagne_id", table_name="objectifs_pdv")
    op.drop_table("objectifs_pdv")
    op.drop_table("campagnes_objectifs")
    op.add_column("points_de_vente", sa.Column("stock_depart", sa.Integer, nullable=False, server_default="0"))
    op.add_column("points_de_vente", sa.Column("stock_depart_le", sa.Date))
    op.create_check_constraint("ck_points_de_vente_stock_depart", "points_de_vente", "stock_depart >= 0")
    op.add_column(
        "recrutements", sa.Column("sur_stock_depart", sa.Boolean, nullable=False, server_default="false")
    )


def downgrade() -> None:
    op.drop_column("recrutements", "sur_stock_depart")
    op.drop_constraint("ck_points_de_vente_stock_depart", "points_de_vente", type_="check")
    op.drop_column("points_de_vente", "stock_depart_le")
    op.drop_column("points_de_vente", "stock_depart")
    op.create_table(
        "campagnes_objectifs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("nom", sa.String(80), nullable=False, unique=True),
        sa.Column("date_debut", sa.Date, nullable=False),
        sa.Column("date_fin", sa.Date, nullable=False),
        sa.Column("nom_fichier", sa.String(255)),
        sa.Column("importe_par_id", sa.Integer, sa.ForeignKey("utilisateurs.id", ondelete="SET NULL")),
        sa.Column("importe_le", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("date_fin >= date_debut", name="ck_campagnes_objectifs_periode"),
    )
    op.create_table(
        "objectifs_pdv",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "campagne_id", sa.Integer, sa.ForeignKey("campagnes_objectifs.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("pdv_id", sa.Integer, sa.ForeignKey("points_de_vente.id", ondelete="CASCADE"), nullable=False),
        sa.Column("objectif", sa.Integer, nullable=False),
        sa.UniqueConstraint("campagne_id", "pdv_id", name="uq_objectifs_pdv_campagne_pdv"),
        sa.CheckConstraint("objectif >= 0", name="ck_objectifs_pdv_positif"),
    )
    op.create_index("ix_objectifs_pdv_campagne_id", "objectifs_pdv", ["campagne_id"])
