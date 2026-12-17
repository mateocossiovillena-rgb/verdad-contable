"""Tablas de la base de datos."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

DINERO = Numeric(14, 2)

ROL_DUENO = "dueno"
ROL_ENCARGADO = "encargado"

TIPOS_GASTO = {
    "material": "Material",
    "mano_obra": "Mano de obra",
    "subcontrato": "Contratista",
    "caja_chica": "Gastos menores",
    "transporte": "Transporte",
}


def ahora() -> datetime:
    return datetime.now(UTC)


class Usuario(Base):
    __tablename__ = "usuario"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120))
    correo: Mapped[str | None] = mapped_column(String(200), unique=True)
    telefono: Mapped[str | None] = mapped_column(String(30), unique=True)
    rol: Mapped[str] = mapped_column(String(20))
    clave_hash: Mapped[str] = mapped_column(String(200))
    # Los encargados pertenecen al dueño que los invitó.
    dueno_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)
    # Pautas del dueño para los reportes diarios de su personal (las lee el análisis).
    pautas_reportes: Mapped[str] = mapped_column(Text, default="", server_default="")


class Obra(Base):
    __tablename__ = "obra"

    id: Mapped[int] = mapped_column(primary_key=True)
    dueno_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), index=True)
    nombre: Mapped[str] = mapped_column(String(160))
    ubicacion: Mapped[str] = mapped_column(String(200), default="")
    cliente: Mapped[str] = mapped_column(String(160), default="", server_default="")
    fecha_inicio: Mapped[date] = mapped_column(Date)
    # Si la obra tiene cronograma, se ajusta sola al fin de la última actividad.
    fecha_fin: Mapped[date] = mapped_column(Date)
    moneda: Mapped[str] = mapped_column(String(8), default="Bs")
    presupuesto_total: Mapped[Decimal | None] = mapped_column(DINERO)
    umbral_amarillo: Mapped[Decimal] = mapped_column(Numeric(4, 2), default=Decimal("0.90"))
    umbral_rojo: Mapped[Decimal] = mapped_column(Numeric(4, 2), default=Decimal("0.80"))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)

    partidas: Mapped[list[Partida]] = relationship(back_populates="obra", order_by="Partida.orden")


class Asignacion(Base):
    __tablename__ = "asignacion"

    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), primary_key=True)
    obra_id: Mapped[int] = mapped_column(ForeignKey("obra.id", ondelete="CASCADE"), primary_key=True)


class Partida(Base):
    __tablename__ = "partida"

    id: Mapped[int] = mapped_column(primary_key=True)
    obra_id: Mapped[int] = mapped_column(ForeignKey("obra.id", ondelete="CASCADE"), index=True)
    codigo: Mapped[str] = mapped_column(String(20), default="")
    nombre: Mapped[str] = mapped_column(String(160))
    fase: Mapped[str] = mapped_column(String(80), default="")
    fecha_inicio: Mapped[date | None] = mapped_column(Date)
    fecha_fin: Mapped[date | None] = mapped_column(Date)
    presupuesto: Mapped[Decimal] = mapped_column(DINERO, default=Decimal("0"))
    orden: Mapped[int] = mapped_column(Integer, default=0)
    # Partida automática donde caen los gastos que no se asignan a otra.
    es_generales: Mapped[bool] = mapped_column(Boolean, default=False)
    # Partida de una actividad del cronograma: nombre, fase, fechas y presupuesto (su costo) vienen de la
    # actividad y se actualizan en cada recálculo (`servicios.sincronizar_partidas`).
    desde_cronograma: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    actividad_id: Mapped[int | None] = mapped_column(ForeignKey("actividad.id", ondelete="SET NULL"), unique=True)

    obra: Mapped[Obra] = relationship(back_populates="partidas")


class Avance(Base):
    """Observación de avance físico. Solo se agregan; nunca se editan."""

    __tablename__ = "avance"

    id: Mapped[int] = mapped_column(primary_key=True)
    partida_id: Mapped[int] = mapped_column(ForeignKey("partida.id", ondelete="CASCADE"), index=True)
    fecha: Mapped[date] = mapped_column(Date)
    porcentaje: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    nota: Mapped[str] = mapped_column(Text, default="")
    foto: Mapped[str | None] = mapped_column(String(80))
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    # Identificador generado en el celular para no duplicar al reenviar sin señal.
    id_cliente: Mapped[str | None] = mapped_column(String(64), unique=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)


class Gasto(Base):
    """Gasto de obra. No se borra: se anula indicando el motivo."""

    __tablename__ = "gasto"

    id: Mapped[int] = mapped_column(primary_key=True)
    obra_id: Mapped[int] = mapped_column(ForeignKey("obra.id", ondelete="CASCADE"), index=True)
    partida_id: Mapped[int] = mapped_column(ForeignKey("partida.id"), index=True)
    fecha: Mapped[date] = mapped_column(Date, index=True)
    # monto = cantidad × precio unitario (los gastos antiguos solo tienen monto).
    monto: Mapped[Decimal] = mapped_column(DINERO)
    cantidad: Mapped[Decimal | None] = mapped_column(Numeric(14, 3))
    unidad: Mapped[str] = mapped_column(String(20), default="", server_default="")
    precio_unitario: Mapped[Decimal | None] = mapped_column(DINERO)
    tipo: Mapped[str] = mapped_column(String(20))
    descripcion: Mapped[str] = mapped_column(Text, default="")
    con_factura: Mapped[bool] = mapped_column(Boolean, default=False)
    foto: Mapped[str | None] = mapped_column(String(80))
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    id_cliente: Mapped[str | None] = mapped_column(String(64), unique=True)
    # Si el gasto se cargó desde la lista de insumos: cuál, cuánto y a qué precio se pagó.
    insumo_id: Mapped[int | None] = mapped_column(ForeignKey("insumo.id", ondelete="SET NULL"))
    cantidad: Mapped[Decimal | None] = mapped_column(Numeric(14, 3))
    precio_unitario: Mapped[Decimal | None] = mapped_column(DINERO)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)
    # Última corrección (los gastos se pueden corregir mientras el día está abierto).
    editado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    editado_por: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    anulado: Mapped[bool] = mapped_column(Boolean, default=False)
    motivo_anulacion: Mapped[str] = mapped_column(Text, default="")
    anulado_por: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))


TIPOS_INSUMO = {
    "material": "Material",
    "mano_obra": "Mano de obra",
    "subcontrato": "Contratista",
    "transporte": "Transporte",
}


class Insumo(Base):
    """Material, mano de obra o servicio con su precio, en la lista de cada dueño.

    Sirve para cargar gastos y materiales del cronograma sin escribir todo cada vez. No se borra: se
    desactiva, así los gastos viejos siguen sabiendo de qué insumo eran.
    """

    __tablename__ = "insumo"

    id: Mapped[int] = mapped_column(primary_key=True)
    dueno_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    nombre: Mapped[str] = mapped_column(String(160))
    unidad: Mapped[str] = mapped_column(String(20), default="")
    precio: Mapped[Decimal] = mapped_column(DINERO)
    tipo: Mapped[str] = mapped_column(String(20), default="material")
    proveedor: Mapped[str] = mapped_column(String(160), default="")
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)


# --- Cronograma ---


class Fase(Base):
    """Agrupa actividades del cronograma (ej. Obra gruesa, Instalaciones, Acabados)."""

    __tablename__ = "fase"

    id: Mapped[int] = mapped_column(primary_key=True)
    obra_id: Mapped[int] = mapped_column(ForeignKey("obra.id", ondelete="CASCADE"), index=True)
    nombre: Mapped[str] = mapped_column(String(120))
    orden: Mapped[int] = mapped_column(Integer, default=0)

    actividades: Mapped[list[Actividad]] = relationship(
        back_populates="fase", order_by="Actividad.orden", cascade="all, delete-orphan", passive_deletes=True
    )


class Actividad(Base):
    """Tarea del cronograma. `fecha_inicio`/`fecha_fin` se recalculan al guardar (paso adelante del CPM).

    La holgura y la ruta crítica se calculan al leer (`calculos.cronograma.calcular_holguras`).
    """

    __tablename__ = "actividad"

    id: Mapped[int] = mapped_column(primary_key=True)
    obra_id: Mapped[int] = mapped_column(ForeignKey("obra.id", ondelete="CASCADE"), index=True)
    fase_id: Mapped[int] = mapped_column(ForeignKey("fase.id", ondelete="CASCADE"), index=True)
    nombre: Mapped[str] = mapped_column(String(160))
    duracion_dias: Mapped[int] = mapped_column(Integer)
    # Duración tal como la escribió el usuario (ej. 3 semanas); `duracion_dias` es su equivalente.
    duracion_cantidad: Mapped[Decimal | None] = mapped_column(Numeric(6, 1))
    unidad_duracion: Mapped[str] = mapped_column(String(10), default="dias", server_default="dias")
    # Lo que eligió el usuario; solo se usa si la actividad no tiene predecesoras.
    inicio_manual: Mapped[date | None] = mapped_column(Date)
    fecha_inicio: Mapped[date] = mapped_column(Date)
    fecha_fin: Mapped[date] = mapped_column(Date)
    orden: Mapped[int] = mapped_column(Integer, default=0)

    fase: Mapped[Fase] = relationship(back_populates="actividades")
    predecesoras: Mapped[list[Dependencia]] = relationship(
        foreign_keys="Dependencia.sucesora_id", cascade="all, delete-orphan", passive_deletes=True
    )
    recursos: Mapped[list[RecursoActividad]] = relationship(
        order_by="RecursoActividad.orden", cascade="all, delete-orphan", passive_deletes=True
    )


class Dependencia(Base):
    """Enlace predecesora → sucesora, fin-comienzo (FC). `desfase_dias` es una espera entre las dos
    (ej. fraguado de la losa); `tipo` queda para otros tipos de enlace."""

    __tablename__ = "dependencia"

    predecesora_id: Mapped[int] = mapped_column(ForeignKey("actividad.id", ondelete="CASCADE"), primary_key=True)
    sucesora_id: Mapped[int] = mapped_column(ForeignKey("actividad.id", ondelete="CASCADE"), primary_key=True)
    tipo: Mapped[str] = mapped_column(String(2), default="FC", server_default="FC")
    desfase_dias: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


TIPOS_RECURSO = {"mano_obra": "Mano de obra", "material": "Material"}


class RecursoActividad(Base):
    """Mano de obra o material de una actividad. El costo se calcula al leer (depende de la duración).

    Mano de obra: `cantidad` = personas, `precio_unitario` = costo por persona; si `por_dia`,
    se multiplica por la duración de la actividad (jornal). Material: cantidad × precio unitario.
    """

    __tablename__ = "recurso_actividad"

    id: Mapped[int] = mapped_column(primary_key=True)
    actividad_id: Mapped[int] = mapped_column(ForeignKey("actividad.id", ondelete="CASCADE"), index=True)
    tipo: Mapped[str] = mapped_column(String(20))
    descripcion: Mapped[str] = mapped_column(String(160))
    unidad: Mapped[str] = mapped_column(String(20), default="", server_default="")
    cantidad: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    precio_unitario: Mapped[Decimal] = mapped_column(DINERO)
    por_dia: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    orden: Mapped[int] = mapped_column(Integer, default=0)


# --- Reportes diarios del personal ---


class Empleado(Base):
    """Persona del equipo que manda su reporte diario por WhatsApp (o lo carga el dueño a mano)."""

    __tablename__ = "empleado"

    id: Mapped[int] = mapped_column(primary_key=True)
    dueno_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    nombre: Mapped[str] = mapped_column(String(120))
    # E.164 (+591...). Único en toda la app: es como se reconoce a quien responde por WhatsApp.
    telefono: Mapped[str] = mapped_column(String(20), unique=True)
    rol: Mapped[str] = mapped_column(String(200), default="", server_default="")
    activo: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)


class PedidoReporte(Base):
    """Pedido de reporte mandado por WhatsApp a un empleado para una fecha."""

    __tablename__ = "pedido_reporte"
    __table_args__ = (UniqueConstraint("empleado_id", "fecha"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    empleado_id: Mapped[int] = mapped_column(ForeignKey("empleado.id", ondelete="CASCADE"), index=True)
    fecha: Mapped[date] = mapped_column(Date)
    plan_enviado: Mapped[str] = mapped_column(Text, default="")
    bird_message_id: Mapped[str | None] = mapped_column(String(120), index=True)
    # accepted, delivered, read, failed, rejected, dry_run, error
    estado: Mapped[str] = mapped_column(String(20))
    error: Mapped[str | None] = mapped_column(Text)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)


class RespuestaReporte(Base):
    """Un mensaje del reporte de un día (por WhatsApp) o el reporte cargado a mano."""

    __tablename__ = "respuesta_reporte"

    id: Mapped[int] = mapped_column(primary_key=True)
    empleado_id: Mapped[int] = mapped_column(ForeignKey("empleado.id", ondelete="CASCADE"), index=True)
    fecha_reporte: Mapped[date] = mapped_column(Date, index=True)
    origen: Mapped[str] = mapped_column(String(10))  # whatsapp | manual
    tipo: Mapped[str] = mapped_column(String(30), default="text")
    texto: Mapped[str] = mapped_column(Text, default="")
    webhook_id: Mapped[str | None] = mapped_column(String(120), unique=True)
    recibido_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AnalisisReporte(Base):
    """Lo que devolvió Claude al comparar el reporte del día con el plan de ayer."""

    __tablename__ = "analisis_reporte"
    __table_args__ = (UniqueConstraint("empleado_id", "fecha_reporte"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    empleado_id: Mapped[int] = mapped_column(ForeignKey("empleado.id", ondelete="CASCADE"), index=True)
    fecha_reporte: Mapped[date] = mapped_column(Date)
    resultado: Mapped[dict] = mapped_column(JSON)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)


class WebhookVisto(Base):
    """Entregas de Bird ya procesadas: Bird reintenta con el mismo id."""

    __tablename__ = "webhook_visto"

    webhook_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    tipo: Mapped[str] = mapped_column(String(60), default="")
    recibido_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)
