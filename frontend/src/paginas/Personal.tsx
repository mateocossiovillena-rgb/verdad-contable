import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { api } from "../api";
import type {
  Cumplido,
  DetalleEmpleado,
  DiaPersonal,
  DiaReporte,
  Empleado,
  ResultadoAccion,
  SemanaEmpleado,
  SemanaPersonal,
} from "../tipos";
import { Marco } from "../componentes/Marco";
import { IconoAdelante, IconoAtras, IconoLapiz, IconoMas, IconoPersonal } from "../componentes/iconos";
import {
  AreaTexto,
  avisar,
  Boton,
  BotonIcono,
  Campo,
  Cargando,
  Entrada,
  EstadoVacio,
  Interruptor,
  MensajeError,
  Metrica,
  Pestanas,
  Pildora,
  Tarjeta,
  type Tono,
} from "../componentes/ui";
import { diaSemana, fecha, fechaCorta, hoyISO, sumarDias } from "../formato";

// --- Ayudas ---

function lunesDe(iso: string): string {
  const dia = new Date(iso + "T12:00:00").getDay(); // 0 = domingo
  return sumarDias(iso, dia === 0 ? -6 : 1 - dia);
}

/** 80 % o más: bien. 50 a 79 %: atención. Menos de 50 %: problema. */
function tonoCumplimiento(pct: number | null): Tono {
  if (pct === null) return "neutro";
  if (pct >= 80) return "bien";
  if (pct >= 50) return "atencion";
  return "problema";
}

const RELLENO: Record<Tono, string> = {
  bien: "bg-emerald-600",
  atencion: "bg-amber-500",
  problema: "bg-red-600",
  neutro: "bg-stone-300",
};

const CUMPLIDO: Record<Cumplido, { texto: string; tono: Tono }> = {
  si: { texto: "Hecho", tono: "bien" },
  parcial: { texto: "A medias", tono: "atencion" },
  no: { texto: "No hecho", tono: "problema" },
  sin_info: { texto: "Sin dato", tono: "neutro" },
};

function textoPct(pct: number | null): string {
  return pct === null ? "—" : `${pct} %`;
}

function puntos(n: number): string {
  return n.toLocaleString("es-BO", { maximumFractionDigits: 1 });
}

function BarraCumplimiento({ pct }: { pct: number | null }) {
  return (
    <div className="h-2.5 w-full rounded-full bg-stone-200">
      <div
        className={`h-full rounded-full ${RELLENO[tonoCumplimiento(pct)]}`}
        style={{ width: `${Math.min(100, pct ?? 0)}%` }}
      />
    </div>
  );
}

/** Flechas para moverse de semana (lunes a sábado). */
function ElegirSemana({ lunes, cambiar }: { lunes: string; cambiar: (lunes: string) => void }) {
  const esActual = lunes === lunesDe(hoyISO());
  return (
    <div className="flex items-center gap-2">
      <BotonIcono titulo="Semana anterior" onClick={() => cambiar(sumarDias(lunes, -7))}>
        <IconoAtras />
      </BotonIcono>
      <div className="flex-1 text-center">
        <div className="font-semibold tabular-nums text-stone-900">
          {fechaCorta(lunes)} – {fechaCorta(sumarDias(lunes, 5))}
        </div>
        <div className="text-xs text-stone-600">{esActual ? "Esta semana" : "Lunes a sábado"}</div>
      </div>
      <BotonIcono titulo="Semana siguiente" onClick={() => cambiar(sumarDias(lunes, 7))} disabled={esActual}>
        <IconoAdelante />
      </BotonIcono>
    </div>
  );
}

// --- Pantalla principal ---

type Vista = "semana" | "dia" | "empleados";

/** Pestaña Personal (solo el dueño): reportes diarios y cumplimiento del plan de cada empleado. */
export function Personal() {
  const [parametros, setParametros] = useSearchParams();
  const vista = (parametros.get("ver") as Vista | null) ?? "semana";
  const cambiar = (v: Vista) => setParametros(v === "semana" ? {} : { ver: v }, { replace: true });

  return (
    <Marco titulo="Personal">
      <Pestanas<Vista>
        opciones={[
          { valor: "semana", texto: "Semana" },
          { valor: "dia", texto: "Día" },
          { valor: "empleados", texto: "Empleados" },
        ]}
        activa={vista}
        cambiar={cambiar}
      />
      {vista === "semana" && <VistaSemana />}
      {vista === "dia" && <VistaDia />}
      {vista === "empleados" && <VistaEmpleados />}
    </Marco>
  );
}

function SinEmpleados() {
  return (
    <Tarjeta>
      <EstadoVacio
        icono={<IconoPersonal tamano={28} />}
        texto="Todavía no cargaste a tu gente. Agrega a cada persona con su celular en Empleados."
        accion={
          <Link to="/personal?ver=empleados" className="font-semibold text-marca-700 underline">
            Ir a Empleados
          </Link>
        }
      />
    </Tarjeta>
  );
}

// --- Semana ---

function VistaSemana() {
  const [lunes, setLunes] = useState(() => lunesDe(hoyISO()));
  const semana = useQuery({
    queryKey: ["personal", "semana", lunes],
    queryFn: () => api<SemanaPersonal>(`/api/personal/semana?desde=${lunes}`),
  });

  return (
    <div className="space-y-4">
      <ElegirSemana lunes={lunes} cambiar={setLunes} />
      {semana.isLoading && <Cargando />}
      <MensajeError error={semana.error} reintentar={() => semana.refetch()} />
      {semana.data && semana.data.empleados.length === 0 && <SinEmpleados />}
      {semana.data && semana.data.empleados.length > 0 && (
        <>
          <Tarjeta>
            <Metrica
              etiqueta="Cumplimiento del plan del equipo"
              valor={textoPct(semana.data.cumplimiento_equipo)}
              detalle="De lo que cada uno dijo que haría al día siguiente, cuánto hizo. A medias cuenta la mitad."
              grande
            />
          </Tarjeta>
          <ul className="space-y-3">
            {semana.data.empleados.map((fila) => (
              <li key={fila.empleado.id}>
                <Link to={`/personal/${fila.empleado.id}?desde=${lunes}`} className="block rounded-2xl">
                  <TarjetaSemana fila={fila} />
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

function TarjetaSemana({ fila, tocable = true }: { fila: SemanaEmpleado; tocable?: boolean }) {
  const tono = tonoCumplimiento(fila.cumplimiento_pct);
  return (
    <Tarjeta tocable={tocable} className="space-y-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="truncate font-semibold text-stone-900">{fila.empleado.nombre}</div>
          {fila.empleado.rol && <div className="truncate text-sm text-stone-600">{fila.empleado.rol}</div>}
        </div>
        <div className="text-right">
          <div className="text-2xl font-semibold tracking-tight tabular-nums text-stone-900">
            {textoPct(fila.cumplimiento_pct)}
          </div>
          <div className="text-xs text-stone-600">
            {fila.cumplimiento_pct === null ? "Sin análisis" : "cumplimiento"}
          </div>
        </div>
      </div>
      <BarraCumplimiento pct={fila.cumplimiento_pct} />
      <div className="flex flex-wrap items-center gap-2 text-sm text-stone-600">
        <span className="tabular-nums">
          {fila.dias_reportados}/{fila.dias_habiles} días con reporte
        </span>
        {fila.pasos > 0 && (
          <span className="tabular-nums">
            · {puntos(fila.puntos)} de {fila.pasos} pasos
          </span>
        )}
        {fila.problemas_sin_avisar > 0 && (
          <Pildora tono="atencion">
            {fila.problemas_sin_avisar} {fila.problemas_sin_avisar === 1 ? "problema" : "problemas"} sin avisar al
            cliente
          </Pildora>
        )}
        {tono === "problema" && <Pildora tono="problema">Hacer seguimiento</Pildora>}
      </div>
      <PuntosDias dias={fila.dias} />
    </Tarjeta>
  );
}

/** Un casillero por día: el color es el cumplimiento y la letra dice el día (no depende solo del color). */
function PuntosDias({ dias }: { dias: SemanaEmpleado["dias"] }) {
  const hoy = hoyISO();
  return (
    <div className="grid grid-cols-6 gap-1.5">
      {dias.map((d) => {
        const futuro = d.fecha > hoy;
        const fondo = futuro
          ? "bg-stone-50 text-stone-400"
          : !d.respondio
            ? "bg-white text-stone-500 ring-1 ring-inset ring-stone-300 border-dashed"
            : d.cumplimiento_pct === null
              ? "bg-stone-100 text-stone-700"
              : {
                  bien: "bg-emerald-50 text-emerald-800",
                  atencion: "bg-amber-50 text-amber-900",
                  problema: "bg-red-50 text-red-800",
                  neutro: "bg-stone-100 text-stone-700",
                }[tonoCumplimiento(d.cumplimiento_pct)];
        const estado = futuro
          ? "todavía no"
          : !d.respondio
            ? "sin reporte"
            : d.cumplimiento_pct === null
              ? "con reporte, sin análisis"
              : `${d.cumplimiento_pct} %`;
        return (
          <div
            key={d.fecha}
            className={`rounded-lg px-1 py-1.5 text-center ${fondo}`}
            title={`${diaSemana(d.fecha)} ${fecha(d.fecha)}: ${estado}`}
          >
            <div className="text-[11px] font-medium uppercase">{diaSemana(d.fecha)}</div>
            <div className="text-xs font-semibold tabular-nums">
              {futuro ? "" : !d.respondio ? "—" : d.cumplimiento_pct === null ? "✓" : d.cumplimiento_pct}
            </div>
          </div>
        );
      })}
    </div>
  );
}

// --- Día ---

function VistaDia() {
  const [dia, setDia] = useState(hoyISO);
  const cliente = useQueryClient();
  const datos = useQuery({
    queryKey: ["personal", "dia", dia],
    queryFn: () => api<DiaPersonal>(`/api/personal/dia?fecha=${dia}`),
  });
  const analizar = useMutation({
    mutationFn: () => api<ResultadoAccion[]>(`/api/personal/analizar?fecha=${dia}`, "POST"),
    onSuccess: (r) => {
      cliente.invalidateQueries({ queryKey: ["personal"] });
      const errores = r.filter((x) => x.estado === "error").length;
      avisar(
        r.length === 0
          ? "No hay reportes para analizar ese día"
          : errores
            ? `${r.length - errores} analizados, ${errores} con error`
            : `${r.length} ${r.length === 1 ? "reporte analizado" : "reportes analizados"}`,
      );
    },
  });
  const conReporte = datos.data?.empleados.filter((e) => e.dia.respondio).length ?? 0;

  return (
    <div className="space-y-4">
      <div className="flex items-end gap-3">
        <Campo etiqueta="Día">
          <Entrada
            type="date"
            value={dia}
            max={hoyISO()}
            onChange={(e) => e.target.value && setDia(e.target.value)}
            className="tabular-nums"
          />
        </Campo>
        {datos.data?.analisis_activo && conReporte > 0 && (
          <Boton variante="secundario" onClick={() => analizar.mutate()} disabled={analizar.isPending}>
            {analizar.isPending ? "Analizando…" : "Analizar ahora"}
          </Boton>
        )}
      </div>
      <MensajeError error={analizar.error} />
      {datos.data && !datos.data.analisis_activo && (
        <p className="text-sm text-stone-600">
          El análisis con Claude está apagado: se ven los reportes, pero sin cumplimiento. Se prende en el servidor.
        </p>
      )}
      {datos.isLoading && <Cargando />}
      <MensajeError error={datos.error} reintentar={() => datos.refetch()} />
      {datos.data && datos.data.empleados.length === 0 && <SinEmpleados />}
      {datos.data?.empleados.map(({ empleado, dia: d }) => (
        <TarjetaDia key={empleado.id} empleado={empleado} dia={d} />
      ))}
    </div>
  );
}

/** Lo que pasó un día con una persona: su reporte, qué cumplió del plan, problemas y plan de mañana. */
function TarjetaDia({ empleado, dia, titulo }: { empleado: Empleado; dia: DiaReporte; titulo?: string }) {
  const [cargando, setCargando] = useState(false);
  const a = dia.analisis;
  const futuro = dia.fecha > hoyISO();

  return (
    <Tarjeta className="space-y-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="truncate font-semibold text-stone-900">{titulo ?? empleado.nombre}</div>
          <div className="text-sm text-stone-600">
            {titulo ? fecha(dia.fecha) : empleado.rol || fecha(dia.fecha)}
            {dia.pedido_estado && ` · pedido por WhatsApp: ${ESTADO_PEDIDO[dia.pedido_estado] ?? dia.pedido_estado}`}
          </div>
        </div>
        {futuro ? null : !dia.respondio ? (
          <Pildora tono="neutro">Sin reporte</Pildora>
        ) : dia.cumplimiento_pct !== null ? (
          <Pildora tono={tonoCumplimiento(dia.cumplimiento_pct)}>{dia.cumplimiento_pct} % del plan</Pildora>
        ) : (
          <Pildora tono="neutro">Sin análisis</Pildora>
        )}
      </div>

      {dia.mensajes.length > 0 && (
        <section>
          <h3 className="mb-1 text-sm font-medium text-stone-600">Reporte</h3>
          <div className="space-y-2">
            {dia.mensajes.map((m, i) => (
              <div key={i} className="whitespace-pre-wrap rounded-xl bg-stone-50 p-3 text-sm text-stone-800">
                {m.texto || `[${m.tipo}]`}
                <div className="mt-1 text-xs text-stone-500 tabular-nums">
                  {m.origen === "manual" ? "Cargado a mano" : "WhatsApp"} ·{" "}
                  {new Date(m.recibido_en).toLocaleTimeString("es-BO", { hour: "2-digit", minute: "2-digit" })}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {a && (
        <>
          {a.resumen && <p className="text-sm text-stone-800">{a.resumen}</p>}
          {a.pasos_planificados.length > 0 && (
            <section>
              <h3 className="mb-1 text-sm font-medium text-stone-600">
                Plan de ayer{" "}
                <span className="tabular-nums">
                  ({puntos(dia.puntos)} de {dia.pasos} pasos)
                </span>
              </h3>
              <ul className="divide-y divide-stone-100">
                {a.pasos_planificados.map((p, i) => (
                  <li key={i} className="flex items-start justify-between gap-3 py-2 text-sm">
                    <div className="min-w-0">
                      <div className="text-stone-900">{p.paso}</div>
                      {p.motivo && <div className="text-stone-600">{p.motivo}</div>}
                    </div>
                    <Pildora tono={CUMPLIDO[p.cumplido].tono}>{CUMPLIDO[p.cumplido].texto}</Pildora>
                  </li>
                ))}
              </ul>
            </section>
          )}
          {a.problemas.length > 0 && (
            <section>
              <h3 className="mb-1 text-sm font-medium text-stone-600">Problemas</h3>
              <ul className="space-y-1.5">
                {a.problemas.map((p, i) => (
                  <li key={i} className="flex items-start justify-between gap-3 text-sm">
                    <span className="text-stone-900">{p.descripcion}</span>
                    {p.cliente_informado === "si" ? (
                      <Pildora tono="bien">Cliente avisado</Pildora>
                    ) : (
                      <Pildora tono="atencion">
                        {p.cliente_informado === "no" ? "Cliente sin avisar" : "¿Avisó al cliente?"}
                      </Pildora>
                    )}
                  </li>
                ))}
              </ul>
            </section>
          )}
          {a.plan_manana.length > 0 && (
            <section>
              <h3 className="mb-1 flex items-center gap-2 text-sm font-medium text-stone-600">
                Plan para mañana
                {a.cumple_pautas === false && <Pildora tono="atencion">No sigue las pautas</Pildora>}
              </h3>
              <ol className="list-decimal space-y-1 pl-5 text-sm text-stone-900">
                {a.plan_manana.map((p, i) => (
                  <li key={i}>{p}</li>
                ))}
              </ol>
            </section>
          )}
          {a.avance_obra_porcentaje !== null && (
            <p className="text-sm text-stone-800">
              Avance de obra reportado: <span className="font-semibold tabular-nums">{a.avance_obra_porcentaje} %</span>
            </p>
          )}
          {a.intervencion && (
            <section className="rounded-xl border border-amber-200 bg-amber-50 p-3">
              <h3 className="text-sm font-medium text-amber-900">Mensaje sugerido para {empleado.nombre}</h3>
              <p className="mt-1 text-sm text-stone-900">{a.intervencion}</p>
              <button
                type="button"
                className="mt-2 min-h-10 text-sm font-semibold text-amber-900 underline"
                onClick={() =>
                  navigator.clipboard
                    .writeText(a.intervencion)
                    .then(() => avisar("Mensaje copiado"), () => avisar("No se pudo copiar"))
                }
              >
                Copiar mensaje
              </button>
            </section>
          )}
        </>
      )}

      {!futuro &&
        (cargando ? (
          <CargarReporte empleado={empleado} dia={dia.fecha} cerrar={() => setCargando(false)} />
        ) : (
          <button
            type="button"
            className="min-h-10 text-sm font-semibold text-marca-700 underline"
            onClick={() => setCargando(true)}
          >
            {dia.respondio ? "Agregar al reporte a mano" : "Cargar reporte a mano"}
          </button>
        ))}
    </Tarjeta>
  );
}

const ESTADO_PEDIDO: Record<string, string> = {
  accepted: "enviado",
  sent: "enviado",
  delivered: "entregado",
  read: "leído",
  failed: "falló",
  rejected: "rechazado",
  error: "error",
  dry_run: "de prueba (no salió)",
};

function CargarReporte({ empleado, dia, cerrar }: { empleado: Empleado; dia: string; cerrar: () => void }) {
  const [texto, setTexto] = useState("");
  const cliente = useQueryClient();
  const guardar = useMutation({
    mutationFn: () => api(`/api/personal/empleados/${empleado.id}/reportes`, "POST", { fecha: dia, texto }),
    onSuccess: () => {
      cliente.invalidateQueries({ queryKey: ["personal"] });
      avisar(`Reporte de ${empleado.nombre} guardado`);
      cerrar();
    },
  });

  function enviar(ev: FormEvent) {
    ev.preventDefault();
    guardar.mutate();
  }

  return (
    <form onSubmit={enviar} className="space-y-3 border-t border-stone-100 pt-3">
      <Campo etiqueta={`Reporte de ${empleado.nombre} del ${fecha(dia)}`} ayuda="Pega el mensaje de WhatsApp o escríbelo.">
        <AreaTexto
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
          rows={5}
          required
          maxLength={8000}
          autoFocus
          placeholder={"Hoy: 1) revoque muro norte 80 %…\nMañana: 1) terminar revoque 2) comprar cemento…"}
        />
      </Campo>
      <MensajeError error={guardar.error} />
      <div className="flex gap-3">
        <Boton type="button" variante="secundario" className="flex-1" onClick={cerrar}>
          Cancelar
        </Boton>
        <Boton type="submit" className="flex-1" disabled={guardar.isPending || !texto.trim()}>
          {guardar.isPending ? "Guardando…" : "Guardar"}
        </Boton>
      </div>
    </form>
  );
}

// --- Detalle de una persona ---

export function DetallePersonal() {
  const { empleadoId } = useParams();
  const [parametros, setParametros] = useSearchParams();
  const lunes = lunesDe(parametros.get("desde") ?? hoyISO());
  const detalle = useQuery({
    queryKey: ["personal", "empleado", empleadoId, lunes],
    queryFn: () => api<DetalleEmpleado>(`/api/personal/empleados/${empleadoId}?desde=${lunes}`),
  });
  const hoy = hoyISO();

  return (
    <Marco titulo={detalle.data?.semana.empleado.nombre ?? "Personal"} volver="/personal">
      <ElegirSemana lunes={lunes} cambiar={(l) => setParametros({ desde: l }, { replace: true })} />
      {detalle.isLoading && <Cargando />}
      <MensajeError error={detalle.error} reintentar={() => detalle.refetch()} />
      {detalle.data && (
        <>
          <TarjetaSemana fila={detalle.data.semana} tocable={false} />
          {detalle.data.dias
            .filter((d) => d.fecha <= hoy)
            .reverse()
            .map((d) => (
              <TarjetaDia
                key={d.fecha}
                empleado={detalle.data.semana.empleado}
                dia={d}
                titulo={`${diaSemana(d.fecha)} ${fechaCorta(d.fecha)}`}
              />
            ))}
        </>
      )}
    </Marco>
  );
}

// --- Empleados y pautas ---

function VistaEmpleados() {
  const empleados = useQuery({ queryKey: ["personal", "empleados"], queryFn: () => api<Empleado[]>("/api/personal/empleados") });
  const [editando, setEditando] = useState<number | null>(null);
  const cliente = useQueryClient();
  const pedir = useMutation({
    mutationFn: () => api<ResultadoAccion[]>("/api/personal/pedir", "POST"),
    onSuccess: (r) => {
      cliente.invalidateQueries({ queryKey: ["personal"] });
      const enviados = r.filter((x) => x.estado !== "ya_enviado" && x.estado !== "error").length;
      const errores = r.filter((x) => x.estado === "error").length;
      avisar(
        errores
          ? `${errores} no se pudieron mandar`
          : enviados
            ? `Pedido mandado a ${enviados}`
            : "Hoy ya se pidió el reporte a todos",
      );
    },
  });

  return (
    <div className="space-y-4">
      <p className="text-sm text-stone-600">
        Cada día de lunes a sábado, a las 4 PM, a cada persona le llega por WhatsApp el pedido de su reporte con el
        plan que mandó el día anterior. Su respuesta aparece en Día.
      </p>
      {empleados.isLoading && <Cargando />}
      <MensajeError error={empleados.error} reintentar={() => empleados.refetch()} />
      {empleados.data && empleados.data.length > 0 && (
        <Tarjeta className="p-0">
          <ul className="divide-y divide-stone-100">
            {empleados.data.map((e) =>
              editando === e.id ? (
                <li key={e.id} className="p-4">
                  <FormEmpleado empleado={e} cerrar={() => setEditando(null)} />
                </li>
              ) : (
                <li key={e.id} className="flex items-start justify-between gap-3 px-4 py-3">
                  <div className="min-w-0 space-y-0.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="truncate font-medium text-stone-900">{e.nombre}</span>
                      {!e.activo && <Pildora tono="neutro">Pausado</Pildora>}
                    </div>
                    <div className="text-sm tabular-nums text-stone-600">{e.telefono}</div>
                    {e.rol && <div className="text-sm text-stone-600">{e.rol}</div>}
                  </div>
                  <BotonIcono titulo={`Editar a ${e.nombre}`} onClick={() => setEditando(e.id)}>
                    <IconoLapiz />
                  </BotonIcono>
                </li>
              ),
            )}
          </ul>
        </Tarjeta>
      )}
      <NuevoEmpleado primero={empleados.data?.length === 0} />
      {empleados.data && empleados.data.some((e) => e.activo) && (
        <div className="space-y-2">
          <Boton variante="secundario" className="w-full" onClick={() => pedir.mutate()} disabled={pedir.isPending}>
            {pedir.isPending ? "Mandando…" : "Pedir el reporte de hoy ahora"}
          </Boton>
          <MensajeError error={pedir.error} />
        </div>
      )}
      <Pautas />
    </div>
  );
}

function NuevoEmpleado({ primero }: { primero: boolean }) {
  const [abierto, setAbierto] = useState(false);
  if (!abierto) {
    return (
      <Boton className="w-full" onClick={() => setAbierto(true)}>
        <IconoMas />
        {primero ? "Agregar a la primera persona" : "Agregar persona"}
      </Boton>
    );
  }
  return (
    <Tarjeta>
      <FormEmpleado cerrar={() => setAbierto(false)} />
    </Tarjeta>
  );
}

function FormEmpleado({ empleado, cerrar }: { empleado?: Empleado; cerrar: () => void }) {
  const [datos, setDatos] = useState({
    nombre: empleado?.nombre ?? "",
    telefono: empleado?.telefono ?? "",
    rol: empleado?.rol ?? "",
    activo: empleado?.activo ?? true,
  });
  const [confirmarBorrado, setConfirmarBorrado] = useState(false);
  const cliente = useQueryClient();
  const listo = () => {
    cliente.invalidateQueries({ queryKey: ["personal"] });
    cerrar();
  };
  const guardar = useMutation({
    mutationFn: () =>
      empleado
        ? api<Empleado>(`/api/personal/empleados/${empleado.id}`, "PUT", datos)
        : api<Empleado>("/api/personal/empleados", "POST", datos),
    onSuccess: (e) => {
      avisar(empleado ? "Cambios guardados" : `${e.nombre} agregado`);
      listo();
    },
  });
  const borrar = useMutation({
    mutationFn: () => api(`/api/personal/empleados/${empleado!.id}`, "DELETE"),
    onSuccess: () => {
      avisar(`${empleado!.nombre} borrado`);
      listo();
    },
  });

  function enviar(ev: FormEvent) {
    ev.preventDefault();
    guardar.mutate();
  }

  return (
    <form onSubmit={enviar} className="space-y-3">
      <h2 className="font-semibold text-stone-900">{empleado ? `Editar a ${empleado.nombre}` : "Nueva persona"}</h2>
      <Campo etiqueta="Nombre">
        <Entrada value={datos.nombre} onChange={(e) => setDatos({ ...datos, nombre: e.target.value })} required autoFocus />
      </Campo>
      <Campo etiqueta="Celular con WhatsApp" ayuda="Si no pones código de país, se toma +591.">
        <Entrada
          type="tel"
          inputMode="tel"
          value={datos.telefono}
          onChange={(e) => setDatos({ ...datos, telefono: e.target.value })}
          placeholder="70000000"
          required
          className="tabular-nums"
        />
      </Campo>
      <Campo etiqueta="Qué hace" ayuda="Opcional. Ej.: albañilería, servicios, diseño y presupuesto.">
        <Entrada value={datos.rol} onChange={(e) => setDatos({ ...datos, rol: e.target.value })} maxLength={200} />
      </Campo>
      {empleado && (
        <Interruptor
          etiqueta="Pedirle el reporte cada día"
          activo={datos.activo}
          cambiar={(activo) => setDatos({ ...datos, activo })}
        />
      )}
      <MensajeError error={guardar.error ?? borrar.error} />
      <div className="flex gap-3">
        <Boton type="button" variante="secundario" className="flex-1" onClick={cerrar}>
          Cancelar
        </Boton>
        <Boton type="submit" className="flex-1" disabled={guardar.isPending}>
          {guardar.isPending ? "Guardando…" : "Guardar"}
        </Boton>
      </div>
      {empleado &&
        (confirmarBorrado ? (
          <div className="space-y-2 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-800">
            <p>Se borran {empleado.nombre} y todos sus reportes. No se puede deshacer. Para conservarlos, mejor pausa.</p>
            <div className="flex gap-3">
              <Boton type="button" variante="secundario" className="flex-1" onClick={() => setConfirmarBorrado(false)}>
                No borrar
              </Boton>
              <Boton type="button" variante="peligro" className="flex-1" onClick={() => borrar.mutate()} disabled={borrar.isPending}>
                Borrar
              </Boton>
            </div>
          </div>
        ) : (
          <button
            type="button"
            className="min-h-10 text-sm font-semibold text-red-700 underline"
            onClick={() => setConfirmarBorrado(true)}
          >
            Borrar a {empleado.nombre}
          </button>
        ))}
    </form>
  );
}

function Pautas() {
  const pautas = useQuery({
    queryKey: ["personal", "pautas"],
    queryFn: () => api<{ texto: string }>("/api/personal/pautas"),
  });
  const [texto, setTexto] = useState<string | null>(null);
  const cliente = useQueryClient();
  const guardar = useMutation({
    mutationFn: () => api<{ texto: string }>("/api/personal/pautas", "PUT", { texto }),
    onSuccess: () => {
      cliente.invalidateQueries({ queryKey: ["personal", "pautas"] });
      avisar("Pautas guardadas");
      setTexto(null);
    },
  });
  const valor = texto ?? pautas.data?.texto ?? "";

  return (
    <Tarjeta className="space-y-3">
      <div>
        <h2 className="font-semibold text-stone-900">Pautas para los reportes</h2>
        <p className="text-sm text-stone-600">
          Con esto se revisa si el plan de mañana de cada persona está bien armado.
        </p>
      </div>
      <MensajeError error={pautas.error} />
      <AreaTexto value={valor} onChange={(e) => setTexto(e.target.value)} rows={7} maxLength={20000} />
      <MensajeError error={guardar.error} />
      {texto !== null && texto !== pautas.data?.texto && (
        <Boton className="w-full" onClick={() => guardar.mutate()} disabled={guardar.isPending}>
          {guardar.isPending ? "Guardando…" : "Guardar pautas"}
        </Boton>
      )}
    </Tarjeta>
  );
}
