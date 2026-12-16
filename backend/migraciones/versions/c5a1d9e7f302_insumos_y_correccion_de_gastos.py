"""lista de insumos con precios y corrección de gastos

Revision ID: c5a1d9e7f302
Revises: b3e9f41c7a20
Create Date: 2026-12-16 17:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c5a1d9e7f302"
down_revision: str | Sequence[str] | None = "b3e9f41c7a20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "insumo",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("dueno_id", sa.Integer(), nullable=False),
        sa.Column("nombre", sa.String(length=160), nullable=False),
        sa.Column("unidad", sa.String(length=20), nullable=False),
        sa.Column("precio", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("tipo", sa.String(length=20), nullable=False),
        sa.Column("proveedor", sa.String(length=160), nullable=False),
        sa.Column("activo", sa.Boolean(), nullable=False),
        sa.Column("actualizado_en", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["dueno_id"], ["usuario.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("insumo", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_insumo_dueno_id"), ["dueno_id"], unique=False)

    with op.batch_alter_table("gasto", schema=None) as batch_op:
        batch_op.add_column(sa.Column("insumo_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("cantidad", sa.Numeric(precision=14, scale=3), nullable=True))
        batch_op.add_column(sa.Column("precio_unitario", sa.Numeric(precision=14, scale=2), nullable=True))
        batch_op.add_column(sa.Column("editado_en", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("editado_por", sa.Integer(), nullable=True))
        batch_op.create_foreign_key("fk_gasto_insumo", "insumo", ["insumo_id"], ["id"], ondelete="SET NULL")
        batch_op.create_foreign_key("fk_gasto_editado_por", "usuario", ["editado_por"], ["id"])


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("gasto", schema=None) as batch_op:
        batch_op.drop_constraint("fk_gasto_editado_por", type_="foreignkey")
        batch_op.drop_constraint("fk_gasto_insumo", type_="foreignkey")
        batch_op.drop_column("editado_por")
        batch_op.drop_column("editado_en")
        batch_op.drop_column("precio_unitario")
        batch_op.drop_column("cantidad")
        batch_op.drop_column("insumo_id")
    with op.batch_alter_table("insumo", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_insumo_dueno_id"))
    op.drop_table("insumo")
