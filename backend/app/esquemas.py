"""Formas de los datos que entran y salen de la API."""

from __future__ import annotations

from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, model_validator

from app.calculos import cronograma as cr

# El dinero se calcula con Decimal y se envía como número al navegador.
Dinero = Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]
DineroOpcional = Annotated[
    Decimal | None,
    PlainSerializer(lambda v: None if v is None else float(v), return_type=float | None, when_used="json"),
]
MontoEntrada = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]
TipoGasto = Literal["material", "mano_obra", "subcontrato", "caja_chica", "transporte"]
TipoInsumo = Literal["material", "mano_obra", "subcontrato", "transporte"]
Moneda = Literal["Bs", "USD"]


class Modelo(BaseModel):
    model_config = ConfigDict(from_attributes=True)


def total_gasto(cantidad: Decimal, precio_unitario: Decimal) -> Decimal:
    """Total de un gasto: cantidad × precio unitario, redondeado al centavo."""
    return (cantidad * precio_unitario).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _validar_fechas(inicio: date | None, fin: date | None) -> None:
    if inicio and fin and fin < inicio:
        raise ValueError("La fecha de fin no puede ser anterior a la de inicio")


# --- Sesión y usuarios ---


class RegistroDueno(BaseModel):
    nombre: str = Field(min_length=2, max_length=120)
    correo: str = Field(min_length=5, max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    clave: str = Field(min_length=8, max_length=200)


class Ingreso(BaseModel):
    usuario: str = Field(min_length=3, description="Correo (dueño) o teléfono (encargado)")
    clave: str = Field(min_length=1)


class UsuarioSalida(Modelo):
    id: int
    nombre: str
    correo: str | None
    telefono: str | None
    rol: str
    activo: bool


class Sesion(BaseModel):
    token: str
    usuario: UsuarioSalida


class EncargadoNuevo(BaseModel):
    nombre: str = Field(min_length=2, max_length=120)
    telefono: str = Field(min_length=7, max_length=30, pattern=r"^\+?[0-9 ]+$")
    pin: str = Field(pattern=r"^[0-9]{6}$", description="PIN de 6 dígitos")
    obra_ids: list[int] = []


class EncargadoCambios(BaseModel):
    nombre: str | None = Field(default=None, min_length=2, max_length=120)
    pin: str | None = Field(default=None, pattern=r"^[0-9]{6}$")
    activo: bool | None = None
    obra_ids: list[int] | None = None


class EncargadoSalida(UsuarioSalida):
    obra_ids: list[int] = []


# --- Obras y partidas ---


class ObraEntrada(BaseModel):
    nombre: str = Field(min_length=2, max_length=160)
    ubicacion: str = Field(default="", max_length=200)
    cliente: str = Field(default="", max_length=160)
    fecha_inicio: date
    # Opcional: si no se indica, la obra termina donde termina su cronograma.
    fecha_fin: date | None = None
    moneda: Moneda = "Bs"
    presupuesto_total: MontoEntrada | None = None
    umbral_amarillo: Decimal = Field(default=Decimal("0.90"), gt=0, le=2, decimal_places=2)
    umbral_rojo: Decimal = Field(default=Decimal("0.80"), gt=0, le=2, decimal_places=2)

    @model_validator(mode="after")
    def _coherente(self):
        _validar_fechas(self.fecha_inicio, self.fecha_fin)
        if self.umbral_rojo > self.umbral_amarillo:
            raise ValueError("El umbral rojo debe ser menor o igual al amarillo")
        return self


class ObraSalida(Modelo):
    id: int
    nombre: str
    ubicacion: str
    cliente: str
    fecha_inicio: date
    fecha_fin: date
    moneda: str
    presupuesto_total: DineroOpcional = None
    umbral_amarillo: Dinero
    umbral_rojo: Dinero


class ObraResumen(ObraSalida):
    """Para el encargado solo se llena `gastado_hoy`; los totales los ve el dueño."""

    gastado_hoy: Dinero
    presupuesto: DineroOpcional = None
    gastado: DineroOpcional = None
    avance_real: float | None = None
    avance_planificado: float | None = None
    spi: float | None = None
    cpi: float | None = None
    semaforo: str | None = None
    alertas: int = 0


class PartidaEntrada(BaseModel):
    codigo: str = Field(default="", max_length=20)
    nombre: str = Field(min_length=1, max_length=160)
    fase: str = Field(default="", max_length=80)
    fecha_inicio: date | None = None
    fecha_fin: date | None = None
    presupuesto: MontoEntrada = Decimal("0")
    orden: int | None = None

    @model_validator(mode="after")
    def _coherente(self):
        _validar_fechas(self.fecha_inicio, self.fecha_fin)
        return self


class PartidaSalida(Modelo):
    id: int
    obra_id: int
    codigo: str
    nombre: str
    fase: str
    fecha_inicio: date | None
    fecha_fin: date | None
    presupuesto: Dinero
    orden: int
    es_generales: bool
    desde_cronograma: bool = False
    actividad_id: int | None = None
    porcentaje_avance: float = 0


# --- Avances y gastos ---


class AvanceEntrada(BaseModel):
    fecha: date | None = None
    porcentaje: Decimal = Field(ge=0, le=100, decimal_places=2)
    nota: str = Field(default="", max_length=2000)
    foto_base64: str | None = None
    id_cliente: str | None = Field(default=None, max_length=64)


class AvanceSalida(Modelo):
    id: int
    partida_id: int
    fecha: date
    porcentaje: float
    nota: str
    foto: str | None
    usuario_id: int
    creado_en: datetime


class GastoEntrada(BaseModel):
    """Se manda cantidad × precio unitario; `monto` suelto queda solo para registros viejos de la cola."""

    fecha: date | None = None
    cantidad: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=3)
    unidad: str = Field(default="", max_length=20)
    precio_unitario: MontoEntrada | None = None
    monto: MontoEntrada | None = None
    tipo: TipoGasto
    partida_id: int | None = None
    descripcion: str = Field(default="", max_length=2000)
    con_factura: bool = False
    foto_base64: str | None = None
    id_cliente: str | None = Field(default=None, max_length=64)
    # Gasto elegido de la lista de precios.
    insumo_id: int | None = None
    # Guardar el precio pagado como nuevo precio del insumo en la lista.
    actualizar_precio: bool = False

    @model_validator(mode="after")
    def _total(self):
        if self.cantidad is not None or self.precio_unitario is not None:
            if self.cantidad is None or self.precio_unitario is None:
                raise ValueError("Falta la cantidad o el precio unitario")
            self.monto = total_gasto(self.cantidad, self.precio_unitario)
        if self.monto is None or self.monto <= 0:
            raise ValueError("El total debe ser mayor a cero")
        if self.actualizar_precio and self.insumo_id is None:
            raise ValueError("Elige el insumo cuyo precio quieres actualizar")
        return self


class GastoEdicion(GastoEntrada):
    """Corrección de un gasto: se manda completo (la foto solo si se cambia)."""

    quitar_foto: bool = False


class GastoSalida(Modelo):
    id: int
    obra_id: int
    partida_id: int
    partida_nombre: str = ""
    fecha: date
    monto: Dinero
    cantidad: float | None = None
    unidad: str = ""
    precio_unitario: DineroOpcional = None
    tipo: str
    descripcion: str
    con_factura: bool
    foto: str | None
    usuario_id: int
    usuario_nombre: str = ""
    creado_en: datetime
    anulado: bool
    motivo_anulacion: str
    insumo_id: int | None = None
    insumo_nombre: str = ""
    insumo_unidad: str = ""
    editado_en: datetime | None = None


class ImportarGastosEntrada(BaseModel):
    archivo_base64: str = Field(max_length=7_000_000)
    # False: solo vista previa. True: guarda los gastos (si ninguna fila tiene errores).
    confirmar: bool = False


class FilaImportada(BaseModel):
    fila: int
    fecha: date | None
    partida_nombre: str
    tipo: str
    descripcion: str
    cantidad: float | None
    unidad: str
    precio_unitario: DineroOpcional
    monto: DineroOpcional
    con_factura: bool
    errores: list[str]
    ya_importada: bool


class ResultadoImportacion(BaseModel):
    filas: list[FilaImportada]
    nuevas: int
    ya_importadas: int
    con_errores: int
    total: Dinero
    guardadas: int = 0


class Anulacion(BaseModel):
    motivo: str = Field(min_length=3, max_length=500)


# --- Insumos ---


class InsumoEntrada(BaseModel):
    nombre: str = Field(min_length=1, max_length=160)
    unidad: str = Field(default="", max_length=20)
    precio: MontoEntrada
    tipo: TipoInsumo = "material"
    proveedor: str = Field(default="", max_length=160)


class InsumoSalida(Modelo):
    id: int
    nombre: str
    unidad: str
    precio: Dinero
    tipo: str
    proveedor: str
    actualizado_en: datetime


class InsumosVarios(BaseModel):
    """Varios insumos de una vez (ej. pegados desde Excel). Si el nombre ya existe, se actualiza."""

    insumos: list[InsumoEntrada] = Field(min_length=1, max_length=2000)


class ResultadoInsumosVarios(BaseModel):
    nuevos: int
    actualizados: int


# --- Día ---


class Dia(BaseModel):
    obra_id: int
    fecha: date
    gastos: list[GastoSalida]
    total_dia: Dinero
    acumulado: Dinero


# --- Indicadores ---


class AdvertenciaSalida(BaseModel):
    codigo: str
    mensaje: str


class IndicadoresSalida(BaseModel):
    bac: Dinero
    pv: Dinero
    ev: Dinero
    ac: Dinero
    sv: Dinero
    cv: Dinero
    spi: float | None
    cpi: float | None
    eac: DineroOpcional
    avance_planificado: float | None
    avance_real: float | None
    avance_esperado_por_gasto: float | None


class PartidaIndicadores(BaseModel):
    partida: PartidaSalida
    porcentaje_avance: float
    indicadores: IndicadoresSalida
    semaforo: str
    advertencias: list[AdvertenciaSalida]


class PuntoCurvaSalida(BaseModel):
    fecha: date
    pv: Dinero
    ev: DineroOpcional
    ac: DineroOpcional


class IndicadoresObra(BaseModel):
    obra: ObraSalida
    corte: date
    indicadores: IndicadoresSalida
    semaforo: str
    frases: list[str]
    advertencias: list[AdvertenciaSalida]
    partidas: list[PartidaIndicadores]
    curva: list[PuntoCurvaSalida]


# --- Cronograma ---


class FaseEntrada(BaseModel):
    nombre: str = Field(min_length=1, max_length=120)


class OrdenFases(BaseModel):
    ids: list[int] = Field(description="Ids de todas las fases de la obra en el nuevo orden")


TipoRecurso = Literal["mano_obra", "material"]


class RecursoEntrada(BaseModel):
    tipo: TipoRecurso
    descripcion: str = Field(min_length=1, max_length=160, description="Cargo (Albañil) o material (Cemento)")
    unidad: str = Field(default="", max_length=20, description="Solo materiales: bolsa, m³, pieza…")
    cantidad: Decimal = Field(gt=0, max_digits=14, decimal_places=3, description="Personas o cantidad")
    precio_unitario: MontoEntrada = Field(description="Costo por persona o precio por unidad")
    por_dia: bool = Field(default=False, description="Mano de obra pagada por día (jornal)")

    @model_validator(mode="after")
    def _coherente(self):
        if self.tipo == "material":
            self.por_dia = False
        elif self.cantidad != self.cantidad.to_integral_value():
            raise ValueError("La cantidad de personas debe ser un número entero")
        return self


class RecursoSalida(BaseModel):
    id: int
    tipo: str
    descripcion: str
    unidad: str
    cantidad: float
    precio_unitario: Dinero
    por_dia: bool
    costo: Dinero


UnidadDuracion = Literal["dias", "semanas", "meses"]


class ActividadEntrada(BaseModel):
    nombre: str = Field(min_length=1, max_length=160)
    duracion: Decimal | None = Field(default=None, ge=Decimal("0.5"), le=3650, decimal_places=1)
    unidad_duracion: UnidadDuracion = "semanas"
    # Alternativa en días (compatibilidad); si viene `duracion`, se calcula a partir de ella.
    duracion_dias: int | None = Field(default=None, ge=1, le=3650)
    inicio_manual: date | None = Field(default=None, description="Se ignora si hay predecesoras")
    predecesoras: list[int] = []
    fase_id: int | None = Field(default=None, description="Solo al editar, para mover de fase")
    # None = no tocar los recursos que ya tiene; [] = quitarlos todos.
    recursos: list[RecursoEntrada] | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def _duracion(self):
        if self.duracion is not None:
            self.duracion_dias = cr.a_dias(self.duracion, self.unidad_duracion)
            if self.duracion_dias > 3650:
                raise ValueError("La duración no puede pasar de 10 años")
        elif self.duracion_dias is not None:
            self.duracion, self.unidad_duracion = Decimal(self.duracion_dias), "dias"
        else:
            raise ValueError("Falta la duración")
        return self


class ActividadSalida(BaseModel):
    id: int
    fase_id: int
    nombre: str
    duracion_dias: int
    duracion_cantidad: float | None
    unidad_duracion: str
    inicio_manual: date | None
    fecha_inicio: date
    fecha_fin: date
    orden: int
    predecesoras: list[int]
    holgura_dias: int = Field(description="Días que puede atrasarse sin mover el fin de la obra")
    critica: bool = Field(description="En la ruta crítica (holgura 0)")
    recursos: list[RecursoSalida] = []
    costo_mano_obra: Dinero = Decimal("0")
    costo_materiales: Dinero = Decimal("0")
    costo_total: Dinero = Decimal("0")


class FaseSalida(BaseModel):
    id: int
    nombre: str
    orden: int
    actividades: list[ActividadSalida]
    costo_total: Dinero = Decimal("0")


class Cronograma(BaseModel):
    obra: ObraSalida
    hoy: date
    fecha_inicio: date
    fecha_fin: date
    fases: list[FaseSalida]
    costo_mano_obra: Dinero = Decimal("0")
    costo_materiales: Dinero = Decimal("0")
    costo_total: Dinero = Decimal("0")


# --- Reportes diarios del personal ---


class EmpleadoEntrada(BaseModel):
    nombre: str = Field(min_length=1, max_length=120)
    telefono: str = Field(min_length=8, max_length=25, description="Con código de país, ej. +591 70000000")
    rol: str = Field(default="", max_length=200)
    activo: bool = True

    @model_validator(mode="after")
    def _normalizar(self) -> EmpleadoEntrada:
        self.nombre = self.nombre.strip()
        if not self.nombre:
            raise ValueError("Falta el nombre")
        digitos = "".join(c for c in self.telefono if c.isdigit())
        if len(digitos) < 8 or len(digitos) > 15:
            raise ValueError("El teléfono debe tener entre 8 y 15 dígitos")
        if not self.telefono.strip().startswith("+") and len(digitos) == 8:
            digitos = "591" + digitos  # celular boliviano sin código de país
        self.telefono = "+" + digitos
        self.rol = self.rol.strip()
        return self


class EmpleadoSalida(Modelo):
    id: int
    nombre: str
    telefono: str
    rol: str
    activo: bool


class ReporteManualEntrada(BaseModel):
    fecha: date
    texto: str = Field(min_length=1, max_length=8000)


class PautasReportes(BaseModel):
    texto: str = Field(default="", max_length=20000)


class PasoPlan(BaseModel):
    paso: str
    cumplido: Literal["si", "parcial", "no", "sin_info"]
    motivo: str = ""


class ProblemaReporte(BaseModel):
    descripcion: str
    cliente_informado: Literal["si", "no", "sin_info"]


class AnalisisSalida(BaseModel):
    resumen: str = ""
    pasos_planificados: list[PasoPlan] = []
    plan_manana: list[str] = []
    problemas: list[ProblemaReporte] = []
    avance_obra_porcentaje: float | None = None
    cumple_pautas: bool | None = None
    intervencion: str = ""


class MensajeReporte(BaseModel):
    origen: str
    tipo: str
    texto: str
    recibido_en: datetime


class DiaReporte(BaseModel):
    fecha: date
    pedido_estado: str | None
    plan_de_hoy: str | None
    mensajes: list[MensajeReporte]
    respondio: bool
    analisis: AnalisisSalida | None
    cumplimiento_pct: int | None
    pasos: int
    puntos: float
    problemas_sin_avisar: int | None


class DiaCorto(BaseModel):
    fecha: date
    respondio: bool
    cumplimiento_pct: int | None


class SemanaEmpleado(BaseModel):
    empleado: EmpleadoSalida
    cumplimiento_pct: int | None
    pasos: int
    puntos: float
    problemas_sin_avisar: int
    dias_reportados: int
    dias_habiles: int
    dias: list[DiaCorto]


class SemanaPersonal(BaseModel):
    desde: date
    hasta: date
    cumplimiento_equipo: int | None
    empleados: list[SemanaEmpleado]


class DiaEmpleado(BaseModel):
    empleado: EmpleadoSalida
    dia: DiaReporte


class DiaPersonal(BaseModel):
    fecha: date
    analisis_activo: bool
    empleados: list[DiaEmpleado]


class DetalleEmpleado(BaseModel):
    semana: SemanaEmpleado
    dias: list[DiaReporte]
    analisis_activo: bool


class ResultadoAccion(BaseModel):
    empleado: str
    estado: str
    error: str | None = None
