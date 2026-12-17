"""reportes diarios del personal

Empleados, pedidos de reporte por WhatsApp, respuestas, análisis y entregas de webhook ya vistas.
Agrega al usuario las pautas para los reportes.

Revision ID: e4a8c1f3b927
Revises: d7f2b9c40e15
Create Date: 2026-12-17 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e4a8c1f3b927"
down_revision: str | Sequence[str] | None = "d7f2b9c40e15"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table("usuario", schema=None) as batch_op:
        batch_op.add_column(sa.Column("pautas_reportes", sa.Text(), server_default="", nullable=False))

    op.create_table(
        "empleado",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("dueno_id", sa.Integer(), nullable=False),
        sa.Column("nombre", sa.String(length=120), nullable=False),
        sa.Column("telefono", sa.String(length=20), nullable=False),
        sa.Column("rol", sa.String(length=200), server_default="", nullable=False),
        sa.Column("activo", sa.Boolean(), server_default="1", nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["dueno_id"], ["usuario.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("telefono"),
    )
    with op.batch_alter_table("empleado", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_empleado_dueno_id"), ["dueno_id"], unique=False)

    op.create_table(
        "pedido_reporte",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("empleado_id", sa.Integer(), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("plan_enviado", sa.Text(), nullable=False),
        sa.Column("bird_message_id", sa.String(length=120), nullable=True),
        sa.Column("estado", sa.String(length=20), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["empleado_id"], ["empleado.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("empleado_id", "fecha"),
    )
    with op.batch_alter_table("pedido_reporte", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_pedido_reporte_bird_message_id"), ["bird_message_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_pedido_reporte_empleado_id"), ["empleado_id"], unique=False)

    op.create_table(
        "respuesta_reporte",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("empleado_id", sa.Integer(), nullable=False),
        sa.Column("fecha_reporte", sa.Date(), nullable=False),
        sa.Column("origen", sa.String(length=10), nullable=False),
        sa.Column("tipo", sa.String(length=30), nullable=False),
        sa.Column("texto", sa.Text(), nullable=False),
        sa.Column("webhook_id", sa.String(length=120), nullable=True),
        sa.Column("recibido_en", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["empleado_id"], ["empleado.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("webhook_id"),
    )
    with op.batch_alter_table("respuesta_reporte", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_respuesta_reporte_empleado_id"), ["empleado_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_respuesta_reporte_fecha_reporte"), ["fecha_reporte"], unique=False)

    op.create_table(
        "analisis_reporte",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("empleado_id", sa.Integer(), nullable=False),
        sa.Column("fecha_reporte", sa.Date(), nullable=False),
        sa.Column("resultado", sa.JSON(), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["empleado_id"], ["empleado.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("empleado_id", "fecha_reporte"),
    )
    with op.batch_alter_table("analisis_reporte", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_analisis_reporte_empleado_id"), ["empleado_id"], unique=False)

    op.create_table(
        "webhook_visto",
        sa.Column("webhook_id", sa.String(length=120), nullable=False),
        sa.Column("tipo", sa.String(length=60), nullable=False),
        sa.Column("recibido_en", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("webhook_id"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("webhook_visto")
    with op.batch_alter_table("analisis_reporte", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_analisis_reporte_empleado_id"))
    op.drop_table("analisis_reporte")
    with op.batch_alter_table("respuesta_reporte", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_respuesta_reporte_fecha_reporte"))
        batch_op.drop_index(batch_op.f("ix_respuesta_reporte_empleado_id"))
    op.drop_table("respuesta_reporte")
    with op.batch_alter_table("pedido_reporte", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_pedido_reporte_empleado_id"))
        batch_op.drop_index(batch_op.f("ix_pedido_reporte_bird_message_id"))
    op.drop_table("pedido_reporte")
    with op.batch_alter_table("empleado", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_empleado_dueno_id"))
    op.drop_table("empleado")
    with op.batch_alter_table("usuario", schema=None) as batch_op:
        batch_op.drop_column("pautas_reportes")
