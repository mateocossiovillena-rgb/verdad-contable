export type Rol = "dueno" | "encargado";
export type Semaforo = "verde" | "amarillo" | "rojo" | "sin_dato";
export type TipoGasto = "material" | "mano_obra" | "subcontrato" | "caja_chica" | "transporte";

export const TIPOS_GASTO: Record<TipoGasto, string> = {
  material: "Material",
  mano_obra: "Mano de obra",
  subcontrato: "Contratista",
  caja_chica: "Gastos menores",
  transporte: "Transporte",
};

export interface Usuario {
  id: number;
  nombre: string;
  correo: string | null;
  telefono: string | null;
  rol: Rol;
  activo: boolean;
}

export interface Encargado extends Usuario {
  obra_ids: number[];
}

export type Moneda = "Bs" | "USD";

export interface Obra {
  id: number;
  nombre: string;
  ubicacion: string;
  cliente: string;
  fecha_inicio: string;
  fecha_fin: string;
  moneda: Moneda;
  presupuesto_total: number | null;
  umbral_amarillo: number;
  umbral_rojo: number;
}

export interface ObraResumen extends Obra {
  gastado_hoy: number;
  presupuesto: number | null;
  gastado: number | null;
  avance_real: number | null;
  avance_planificado: number | null;
  spi: number | null;
  cpi: number | null;
  semaforo: Semaforo | null;
  alertas: number;
}

export interface Partida {
  id: number;
  obra_id: number;
  codigo: string;
  nombre: string;
  fase: string;
  fecha_inicio: string | null;
  fecha_fin: string | null;
  presupuesto: number;
  orden: number;
  es_generales: boolean;
  /** Sale de una actividad del cronograma: se cambia desde allí, no desde Partidas. */
  desde_cronograma: boolean;
  actividad_id: number | null;
  porcentaje_avance: number;
}

export interface Gasto {
  id: number;
  obra_id: number;
  partida_id: number;
  partida_nombre: string;
  fecha: string;
  monto: number;
  cantidad: number | null;
  unidad: string;
  precio_unitario: number | null;
  tipo: TipoGasto;
  descripcion: string;
  con_factura: boolean;
  foto: string | null;
  usuario_id: number;
  usuario_nombre: string;
  creado_en: string;
  anulado: boolean;
  motivo_anulacion: string;
  insumo_id: number | null;
  insumo_nombre: string;
  insumo_unidad: string;
  editado_en: string | null;
}

export type TipoInsumo = "material" | "mano_obra" | "subcontrato" | "transporte";

export const TIPOS_INSUMO: Record<TipoInsumo, string> = {
  material: "Material",
  mano_obra: "Mano de obra",
  subcontrato: "Contratista",
  transporte: "Transporte",
};

export interface Insumo {
  id: number;
  nombre: string;
  unidad: string;
  precio: number;
  tipo: TipoInsumo;
  proveedor: string;
  actualizado_en: string;
}

export interface Dia {
  obra_id: number;
  fecha: string;
  gastos: Gasto[];
  total_dia: number;
  acumulado: number;
}

export interface FilaImportada {
  fila: number;
  fecha: string | null;
  partida_nombre: string;
  tipo: TipoGasto | "";
  descripcion: string;
  cantidad: number | null;
  unidad: string;
  precio_unitario: number | null;
  monto: number | null;
  con_factura: boolean;
  errores: string[];
  ya_importada: boolean;
}

export interface ResultadoImportacion {
  filas: FilaImportada[];
  nuevas: number;
  ya_importadas: number;
  con_errores: number;
  total: number;
  guardadas: number;
}

export interface Indicadores {
  bac: number;
  pv: number;
  ev: number;
  ac: number;
  sv: number;
  cv: number;
  spi: number | null;
  cpi: number | null;
  eac: number | null;
  avance_planificado: number | null;
  avance_real: number | null;
  avance_esperado_por_gasto: number | null;
}

export interface Advertencia {
  codigo: string;
  mensaje: string;
}

export interface PartidaIndicadores {
  partida: Partida;
  porcentaje_avance: number;
  indicadores: Indicadores;
  semaforo: Semaforo;
  advertencias: Advertencia[];
}

export interface PuntoCurva {
  fecha: string;
  pv: number;
  ev: number | null;
  ac: number | null;
}

export interface IndicadoresObra {
  obra: Obra;
  corte: string;
  indicadores: Indicadores;
  semaforo: Semaforo;
  frases: string[];
  advertencias: Advertencia[];
  partidas: PartidaIndicadores[];
  curva: PuntoCurva[];
}

export type TipoRecurso = "mano_obra" | "material";

export interface Recurso {
  id: number;
  tipo: TipoRecurso;
  descripcion: string;
  unidad: string;
  cantidad: number;
  precio_unitario: number;
  por_dia: boolean;
  costo: number;
}

export type UnidadDuracion = "dias" | "semanas" | "meses";

export interface Actividad {
  id: number;
  fase_id: number;
  nombre: string;
  duracion_dias: number;
  /** Duración tal como la escribió el usuario; `duracion_dias` es su equivalente en días calendario. */
  duracion_cantidad: number | null;
  unidad_duracion: UnidadDuracion;
  inicio_manual: string | null;
  fecha_inicio: string;
  fecha_fin: string;
  orden: number;
  predecesoras: number[];
  holgura_dias: number;
  critica: boolean;
  recursos: Recurso[];
  costo_mano_obra: number;
  costo_materiales: number;
  costo_total: number;
}

export interface Fase {
  id: number;
  nombre: string;
  orden: number;
  actividades: Actividad[];
  costo_total: number;
}

export interface Cronograma {
  obra: Obra;
  hoy: string;
  fecha_inicio: string;
  fecha_fin: string;
  fases: Fase[];
  costo_mano_obra: number;
  costo_materiales: number;
  costo_total: number;
}

// --- Reportes diarios del personal ---

export interface Empleado {
  id: number;
  nombre: string;
  telefono: string;
  rol: string;
  activo: boolean;
}

export type Cumplido = "si" | "parcial" | "no" | "sin_info";

export interface AnalisisReporte {
  resumen: string;
  pasos_planificados: { paso: string; cumplido: Cumplido; motivo: string }[];
  plan_manana: string[];
  problemas: { descripcion: string; cliente_informado: "si" | "no" | "sin_info" }[];
  avance_obra_porcentaje: number | null;
  cumple_pautas: boolean | null;
  intervencion: string;
}

export interface DiaReporte {
  fecha: string;
  pedido_estado: string | null;
  plan_de_hoy: string | null;
  mensajes: { origen: "whatsapp" | "manual"; tipo: string; texto: string; recibido_en: string }[];
  respondio: boolean;
  analisis: AnalisisReporte | null;
  cumplimiento_pct: number | null;
  pasos: number;
  puntos: number;
  problemas_sin_avisar: number | null;
}

export interface SemanaEmpleado {
  empleado: Empleado;
  cumplimiento_pct: number | null;
  pasos: number;
  puntos: number;
  problemas_sin_avisar: number;
  dias_reportados: number;
  dias_habiles: number;
  dias: { fecha: string; respondio: boolean; cumplimiento_pct: number | null }[];
}

export interface SemanaPersonal {
  desde: string;
  hasta: string;
  cumplimiento_equipo: number | null;
  empleados: SemanaEmpleado[];
}

export interface DiaPersonal {
  fecha: string;
  analisis_activo: boolean;
  empleados: { empleado: Empleado; dia: DiaReporte }[];
}

export interface DetalleEmpleado {
  semana: SemanaEmpleado;
  dias: DiaReporte[];
  analisis_activo: boolean;
}

export interface ResultadoAccion {
  empleado: string;
  estado: string;
  error: string | null;
}
