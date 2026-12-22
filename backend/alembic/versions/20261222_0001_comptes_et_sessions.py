"""Comptes utilisateurs, sessions et journal des actions

Revision ID: 0001
Revises:
"""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "utilisateurs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("identifiant", sa.String(50), nullable=False, unique=True),
        sa.Column("nom", sa.String(120), nullable=False),
        sa.Column("telephone", sa.String(30)),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("mot_de_passe_hash", sa.String(255), nullable=False),
        sa.Column("actif", sa.Boolean, nullable=False, server_default="true"),
        sa.Column("doit_changer_mot_de_passe", sa.Boolean, nullable=False, server_default="true"),
        sa.Column("version_jeton", sa.Integer, nullable=False, server_default="0"),
        sa.Column("echecs_connexion", sa.Integer, nullable=False, server_default="0"),
        sa.Column("verrouille_jusqua", sa.DateTime(timezone=True)),
        sa.Column("derniere_connexion", sa.DateTime(timezone=True)),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("modifie_le", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("cree_par_id", sa.Integer, sa.ForeignKey("utilisateurs.id", ondelete="SET NULL")),
        sa.CheckConstraint("role IN ('ADMIN', 'LOGISTIQUE', 'SUIVI_ENTREPOT')", name="ck_utilisateurs_role"),
    )

    op.create_table(
        "jetons_rafraichissement",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "utilisateur_id", sa.Integer, sa.ForeignKey("utilisateurs.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("jeton_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expire_le", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoque_le", sa.DateTime(timezone=True)),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("appareil", sa.String(255)),
    )
    op.create_index(
        "ix_jetons_rafraichissement_utilisateur_id", "jetons_rafraichissement", ["utilisateur_id"]
    )

    op.create_table(
        "journal_actions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("acteur_id", sa.Integer, sa.ForeignKey("utilisateurs.id", ondelete="SET NULL")),
        sa.Column("action", sa.String(50), nullable=False),
        sa.Column("cible_type", sa.String(50)),
        sa.Column("cible_id", sa.Integer),
        sa.Column("details", sa.JSON),
    )
    op.create_index("ix_journal_actions_cree_le", "journal_actions", ["cree_le"])


def downgrade() -> None:
    op.drop_table("journal_actions")
    op.drop_table("jetons_rafraichissement")
    op.drop_table("utilisateurs")
