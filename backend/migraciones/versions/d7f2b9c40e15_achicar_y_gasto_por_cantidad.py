"""achicar la app y gasto por cantidad × precio unitario

Quita las tablas de la estimación desde plano, los hitos y los cierres del día.
Agrega al gasto la cantidad, la unidad y el precio unitario (monto = cantidad × precio unitario).

Revision ID: d7f2b9c40e15
Revises: b3e9f41c7a20
Create Date: 2026-12-17 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d7f2b9c40e15"
down_revision: str | Sequence[str] | None = "b3e9f41c7a20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table("estimacion", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_estimacion_obra_id"))
    op.drop_table("estimacion")
    with op.batch_alter_table("mapeo_capa", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_mapeo_capa_dueno_id"))
    op.drop_table("mapeo_capa")
    with op.batch_alter_table("hito", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_hito_obra_id"))
    op.drop_table("hito")
    with op.batch_alter_table("cierre_dia", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_cierre_dia_obra_id"))
    op.drop_table("cierre_dia")

    with op.batch_alter_table("gasto", schema=None) as batch_op:
        batch_op.add_column(sa.Column("cantidad", sa.Numeric(14, 3), nullable=True))
        batch_op.add_column(sa.Column("unidad", sa.String(20), server_default="", nullable=False))
        batch_op.add_column(sa.Column("precio_unitario", sa.Numeric(14, 2), nullable=True))


def downgrade() -> None:
    """Downgrade schema: vuelven las columnas y las tablas, vacías."""
    with op.batch_alter_table("gasto", schema=None) as batch_op:
        batch_op.drop_column("precio_unitario")
        batch_op.drop_column("unidad")
        batch_op.drop_column("cantidad")

    op.create_table(
        "cierre_dia",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("obra_id", sa.Integer(), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("total_dia", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("acumulado", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["obra_id"], ["obra.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuario.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("obra_id", "fecha"),
    )
    with op.batch_alter_table("cierre_dia", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_cierre_dia_obra_id"), ["obra_id"], unique=False)

    op.create_table(
        "hito",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("obra_id", sa.Integer(), nullable=False),
        sa.Column("nombre", sa.String(length=160), nullable=False),
        sa.Column("fecha_prevista", sa.Date(), nullable=False),
        sa.Column("fecha_real", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(["obra_id"], ["obra.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("hito", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_hito_obra_id"), ["obra_id"], unique=False)

    op.create_table(
        "mapeo_capa",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("dueno_id", sa.Integer(), nullable=False),
        sa.Column("capa", sa.String(length=120), nullable=False),
        sa.Column("rol", sa.String(length=20), nullable=False),
        sa.ForeignKeyConstraint(["dueno_id"], ["usuario.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dueno_id", "capa"),
    )
    with op.batch_alter_table("mapeo_capa", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_mapeo_capa_dueno_id"), ["dueno_id"], unique=False)

    op.create_table(
        "estimacion",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("obra_id", sa.Integer(), nullable=False),
        sa.Column("creado_por", sa.Integer(), nullable=False),
        sa.Column("tipo_archivo", sa.String(length=4), nullable=False),
        sa.Column("nombre_archivo", sa.String(length=200), nullable=False),
        sa.Column("archivo", sa.String(length=80), nullable=False),
        sa.Column("paso", sa.String(length=20), nullable=False),
        sa.Column("unidades", sa.Integer(), nullable=True),
        sa.Column("lectura", sa.JSON(), nullable=False),
        sa.Column("capas", sa.JSON(), nullable=False),
        sa.Column("plantas", sa.JSON(), nullable=False),
        sa.Column("formulario", sa.JSON(), nullable=True),
        sa.Column("medicion", sa.JSON(), nullable=True),
        sa.Column("ediciones", sa.JSON(), nullable=False),
        sa.Column("ejecucion", sa.JSON(), nullable=True),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actualizado_en", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["creado_por"], ["usuario.id"]),
        sa.ForeignKeyConstraint(["obra_id"], ["obra.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("estimacion", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_estimacion_obra_id"), ["obra_id"], unique=False)
