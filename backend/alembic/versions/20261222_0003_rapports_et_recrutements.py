"""Imports du rapport journalier, lignes brutes et recrutements rapprochés

Revision ID: 0003
Revises: 0002
"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "imports_rapport",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("date_debut", sa.Date, nullable=False),
        sa.Column("date_fin", sa.Date, nullable=False),
        sa.Column("distributeur", sa.String(20)),
        sa.Column("nom_fichier", sa.String(255)),
        sa.Column("empreinte", sa.String(64), nullable=False),
        sa.Column("nb_lignes", sa.Integer, nullable=False),
        sa.Column("nb_recrutements", sa.Integer, nullable=False),
        sa.Column("nb_rapproches", sa.Integer, nullable=False),
        sa.Column("nb_ecarts", sa.Integer, nullable=False),
        sa.Column("mouvements", sa.JSON),
        sa.Column("statut", sa.String(12), nullable=False),
        sa.Column("importe_par_id", sa.Integer, sa.ForeignKey("utilisateurs.id", ondelete="SET NULL")),
        sa.Column("importe_le", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("cloture_le", sa.DateTime(timezone=True)),
    )
    # Garde-fou : deux imports actifs pour la même période sont impossibles, même en cas de double clic.
    op.create_index(
        "uq_imports_rapport_periode_active",
        "imports_rapport",
        ["date_debut", "date_fin"],
        unique=True,
        postgresql_where=sa.text("statut = 'ACTIF'"),
    )

    op.create_table(
        "rapport_lignes",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("import_id", sa.Integer, sa.ForeignKey("imports_rapport.id", ondelete="CASCADE"), nullable=False),
        sa.Column("no_ligne", sa.Integer, nullable=False),
        sa.Column("groupe", sa.String(80)),
        sa.Column("numdist", sa.String(20), nullable=False),
        sa.Column("nomdist", sa.String(150)),
        sa.Column("numabo", sa.String(30)),
        sa.Column("date_mouvement", sa.DateTime),
        sa.Column("cmouvmt", sa.String(20), nullable=False),
        sa.Column("carticle", sa.String(30)),
        sa.Column("larticle", sa.String(150)),
        sa.Column("montant_ttc", sa.Numeric(14, 2)),
        sa.Column("numcarte", sa.String(30)),
        sa.Column("donnees", sa.JSON, nullable=False),
    )
    op.create_index("ix_rapport_lignes_import_id", "rapport_lignes", ["import_id"])
    op.create_index("ix_rapport_lignes_numdist", "rapport_lignes", ["numdist"])

    op.create_table(
        "recrutements",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("import_id", sa.Integer, sa.ForeignKey("imports_rapport.id", ondelete="CASCADE"), nullable=False),
        sa.Column("numdist", sa.String(20), nullable=False),
        sa.Column("nomdist", sa.String(150)),
        sa.Column("pdv_id", sa.Integer, sa.ForeignKey("points_de_vente.id")),
        sa.Column("numabo", sa.String(30), nullable=False),
        sa.Column("numcarte", sa.String(30), nullable=False),
        sa.Column("article", sa.String(150)),
        sa.Column("date_vente", sa.DateTime),
        sa.Column("decodeur_id", sa.Integer, sa.ForeignKey("decodeurs.id", ondelete="SET NULL")),
        sa.Column("stock_modifie", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("ecart", sa.String(30)),
        sa.Column("traite_le", sa.DateTime(timezone=True)),
        sa.Column("traite_par_id", sa.Integer, sa.ForeignKey("utilisateurs.id", ondelete="SET NULL")),
        sa.Column("note", sa.String(255)),
    )
    op.create_index("ix_recrutements_import_id", "recrutements", ["import_id"])
    op.create_index("ix_recrutements_numcarte", "recrutements", ["numcarte"])
    op.create_index("ix_recrutements_ecart", "recrutements", ["ecart"])


def downgrade() -> None:
    op.drop_table("recrutements")
    op.drop_table("rapport_lignes")
    op.drop_table("imports_rapport")
