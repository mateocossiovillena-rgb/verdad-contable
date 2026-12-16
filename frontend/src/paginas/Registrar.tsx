import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import { registrar } from "../cola";
import { dinero, fecha, hoyISO, leerMonto } from "../formato";
import { comprimirFoto } from "../fotos";
import { useSesion } from "../sesion";
import { TIPOS_GASTO, type Gasto, type Insumo, type Partida, type TipoGasto } from "../tipos";
import { useObra } from "./Hoy";
import { filtrarInsumos, useInsumos } from "./Insumos";
import { Marco } from "../componentes/Marco";
import { IconoBuscar, IconoCamara, IconoCerrar, IconoLadrillos } from "../componentes/iconos";
import {
  AreaTexto,
  avisar,
  Boton,
  BotonEnlace,
  Campo,
  Cargando,
  Entrada,
  EstadoVacio,
  Interruptor,
  MensajeError,
  OpcionGrande,
  Selector,
  Tarjeta,
} from "../componentes/ui";

function usePartidas(obraId: string | undefined) {
  return useQuery({
    queryKey: ["partidas", obraId],
    queryFn: () => api<Partida[]>(`/api/obras/${obraId}/partidas`),
  });
}

// La última partida usada viene marcada: en obra se suele registrar varias veces en la misma.
const clavePartida = (obraId: string) => `vc_partida_${obraId}`;

function ultimaPartida(obraId: string): number | null {
  try {
    const valor = localStorage.getItem(clavePartida(obraId));
    return valor ? Number(valor) : null;
  } catch {
    return null;
  }
}

function recordarPartida(obraId: string, partidaId: number) {
  try {
    localStorage.setItem(clavePartida(obraId), String(partidaId));
  } catch {
    /* sin memoria del celular: solo no se recuerda */
  }
}

/** Botón de foto a todo el ancho, con vista previa y opción de quitarla. */
function CampoFoto({ foto, cambiar, texto }: { foto: string | null; cambiar: (f: string | null) => void; texto: string }) {
  const entrada = useRef<HTMLInputElement>(null);
  const [error, setError] = useState<unknown>(null);

  async function elegir(archivo: File | undefined) {
    if (!archivo) return;
    setError(null);
    try {
      cambiar(await comprimirFoto(archivo));
    } catch (e) {
      setError(e);
    }
  }

  return (
    <div className="space-y-2">
      <input
        ref={entrada}
        type="file"
        accept="image/*"
        capture="environment"
        className="hidden"
        onChange={(e) => elegir(e.target.files?.[0])}
      />
      {foto ? (
        <div className="flex items-center gap-3 rounded-xl border border-stone-300 bg-white p-2">
          <img src={foto} alt="Foto adjunta" className="h-16 w-16 rounded-lg object-cover" />
          <span className="flex-1 text-sm text-stone-700">Foto adjunta</span>
          <Boton type="button" variante="fantasma" onClick={() => cambiar(null)}>
            <IconoCerrar tamano={18} />
            Quitar
          </Boton>
        </div>
      ) : (
        <Boton type="button" variante="secundario" className="w-full" onClick={() => entrada.current?.click()}>
          <IconoCamara />
          {texto}
        </Boton>
      )}
      <MensajeError error={error} />
    </div>
  );
}

/** Barra fija sobre el menú inferior con el botón de guardar. */
function BarraGuardar({ children }: { children: ReactNode }) {
  return <div className="sticky bottom-[4.5rem] z-10 -mx-4 bg-stone-50/95 px-4 pb-1 pt-3 backdrop-blur">{children}</div>;
}

const ORDEN_TIPOS: TipoGasto[] = ["material", "mano_obra", "subcontrato", "caja_chica", "transporte"];

/** Texto de un número para un campo (56.5 → "56,5"). */
const aCampo = (n: number | null | undefined) => (n === null || n === undefined ? "" : String(n).replace(".", ","));
const redondear = (n: number) => Math.round(n * 100) / 100;

export function NuevoGasto() {
  const { obraId } = useParams();
  return <FormGasto obraId={obraId!} />;
}

/** Corregir un gasto ya guardado (mientras el día está abierto). */
export function CorregirGasto() {
  const { obraId, gastoId } = useParams();
  const gasto = useQuery({ queryKey: ["gasto", gastoId], queryFn: () => api<Gasto>(`/api/gastos/${gastoId}`) });
  if (!gasto.data) {
    return (
      <Marco titulo="Corregir gasto" volver={`/obras/${obraId}/hoy`}>
        {gasto.isLoading && <Cargando />}
        <MensajeError error={gasto.error} reintentar={() => gasto.refetch()} />
      </Marco>
    );
  }
  return <FormGasto obraId={obraId!} gasto={gasto.data} />;
}

function FormGasto({ obraId, gasto }: { obraId: string; gasto?: Gasto }) {
  const navegar = useNavigate();
  const cliente = useQueryClient();
  const { usuario } = useSesion();
  const obra = useObra(obraId);
  const partidas = usePartidas(obraId);
  const insumos = useInsumos();
  const moneda = obra.data?.moneda ?? "Bs";
  const [monto, setMonto] = useState(aCampo(gasto?.monto));
  const [tipo, setTipo] = useState<TipoGasto>(gasto?.tipo ?? "material");
  const [partidaId, setPartidaId] = useState<number | null>(() => (gasto ? gasto.partida_id : ultimaPartida(obraId)));
  const [descripcion, setDescripcion] = useState(gasto?.descripcion ?? "");
  const [conFactura, setConFactura] = useState(gasto?.con_factura ?? false);
  const [foto, setFoto] = useState<string | null>(null);
  const [quitarFoto, setQuitarFoto] = useState(false);
  const [dia, setDia] = useState(gasto?.fecha ?? hoyISO());
  const [error, setError] = useState<unknown>(null);
  const [enviando, setEnviando] = useState(false);
  // Gasto desde la lista de precios: insumo, cantidad y precio pagado.
  const [insumoId, setInsumoId] = useState<number | null>(gasto?.insumo_id ?? null);
  const [cantidad, setCantidad] = useState(aCampo(gasto?.cantidad));
  const [precio, setPrecio] = useState(aCampo(gasto?.precio_unitario));
  const [guardarPrecio, setGuardarPrecio] = useState(true);
  const [busqueda, setBusqueda] = useState("");

  const listaInsumos = insumos.data ?? [];
  const insumo = listaInsumos.find((i) => i.id === insumoId) ?? null;
  const conInsumo = insumoId !== null;
  const nCantidad = Number(leerMonto(cantidad) ?? 0) || 0;
  const nPrecio = Number(leerMonto(precio) ?? 0) || 0;
  const valor = conInsumo ? redondear(nCantidad * nPrecio) : Number(leerMonto(monto) ?? 0) || 0;
  const precioCambio = insumo !== null && precio !== "" && nPrecio !== insumo.precio;

  const lista = partidas.data ?? [];
  // Si el trabajo recordado ya no existe se registra en gastos generales.
  const partidaValida = lista.some((p) => p.id === partidaId) ? partidaId : null;
  const encontrados = filtrarInsumos(listaInsumos, busqueda).slice(0, busqueda ? 8 : 5);

  function elegirInsumo(i: Insumo) {
    setInsumoId(i.id);
    setPrecio(aCampo(i.precio));
    setCantidad("");
    setBusqueda("");
    setTipo(i.tipo);
  }

  function dejarInsumo() {
    setInsumoId(null);
    setCantidad("");
    setPrecio("");
  }

  async function enviar(e: FormEvent) {
    e.preventDefault();
    if (conInsumo && nCantidad <= 0) {
      setError(new Error("Escribe la cantidad"));
      return;
    }
    if (valor <= 0) {
      setError(new Error(conInsumo ? "Escribe el precio" : "Escribe el monto del gasto"));
      return;
    }
    setEnviando(true);
    setError(null);
    const nombreInsumo = insumo?.nombre ?? gasto?.insumo_nombre ?? "";
    const unidad = insumo?.unidad ?? gasto?.insumo_unidad ?? "";
    const detalle = conInsumo ? `${nombreInsumo} · ${cantidad} ${unidad}`.trim() : "";
    const cuerpo = {
      fecha: dia,
      monto: conInsumo ? null : leerMonto(monto),
      tipo,
      partida_id: partidaValida,
      descripcion: descripcion.trim() || detalle,
      con_factura: conFactura,
      foto_base64: foto,
      insumo_id: insumoId,
      cantidad: conInsumo ? leerMonto(cantidad) : null,
      precio_unitario: conInsumo ? leerMonto(precio) : null,
      actualizar_precio: conInsumo && precioCambio && guardarPrecio && usuario?.rol === "dueno",
    };
    try {
      if (gasto) {
        await api(`/api/gastos/${gasto.id}`, "PUT", { ...cuerpo, quitar_foto: quitarFoto });
        avisar(`Gasto corregido · ${dinero(valor, moneda)}`);
      } else {
        const texto = `${TIPOS_GASTO[tipo]} ${dinero(valor, moneda)}${cuerpo.descripcion ? ` · ${cuerpo.descripcion}` : ""}`;
        const resultado = await registrar(`/api/obras/${obraId}/gastos`, cuerpo, texto);
        avisar(resultado === "enviado" ? `Gasto guardado · ${dinero(valor, moneda)}` : "Guardado en el celular · se enviará solo");
      }
      if (partidaValida !== null) recordarPartida(obraId, partidaValida);
      cliente.invalidateQueries({ queryKey: ["dia", obraId] });
      cliente.invalidateQueries({ queryKey: ["gastos", obraId] });
      cliente.invalidateQueries({ queryKey: ["obras"] });
      if (cuerpo.actualizar_precio) cliente.invalidateQueries({ queryKey: ["insumos"] });
      navegar(`/obras/${obraId}/hoy`);
    } catch (err) {
      setError(err);
    } finally {
      setEnviando(false);
    }
  }

  const simbolo = moneda === "USD" ? "$us" : "Bs";

  return (
    <Marco titulo={gasto ? "Corregir gasto" : "Nuevo gasto"} volver={`/obras/${obraId}/hoy`}>
      <form onSubmit={enviar} className="space-y-4">
        {gasto?.editado_en && (
          <p className="text-sm text-stone-600">Ya se corrigió antes, el {fecha(gasto.editado_en)}.</p>
        )}
        <Tarjeta className="space-y-4">
          {conInsumo ? (
            <div className="space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <span className="block text-sm font-medium text-stone-800">De la lista de precios</span>
                  <span className="block truncate text-lg font-semibold text-stone-900">
                    {insumo?.nombre ?? gasto?.insumo_nombre ?? "Insumo quitado de la lista"}
                  </span>
                </div>
                <Boton type="button" variante="fantasma" onClick={dejarInsumo}>
                  <IconoCerrar tamano={18} />
                  Cambiar
                </Boton>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <Campo etiqueta={`Cantidad${insumo?.unidad || gasto?.insumo_unidad ? ` (${insumo?.unidad || gasto?.insumo_unidad})` : ""}`}>
                  <Entrada
                    inputMode="decimal"
                    value={cantidad}
                    onChange={(e) => setCantidad(e.target.value)}
                    placeholder="0"
                    autoFocus={!gasto}
                    className="text-2xl font-semibold tabular-nums"
                  />
                </Campo>
                <Campo etiqueta={`Precio pagado (${simbolo})`}>
                  <Entrada
                    inputMode="decimal"
                    value={precio}
                    onChange={(e) => setPrecio(e.target.value)}
                    placeholder="0,00"
                    className="text-2xl font-semibold tabular-nums"
                  />
                </Campo>
              </div>
              <div className="flex items-baseline justify-between rounded-xl bg-stone-100 px-3 py-2">
                <span className="text-sm text-stone-700">Total</span>
                <span className="text-2xl font-semibold tabular-nums text-stone-900">{dinero(valor, moneda)}</span>
              </div>
              {precioCambio && usuario?.rol === "dueno" && (
                <Interruptor
                  etiqueta={`Guardar ${dinero(nPrecio, moneda)} como nuevo precio (antes ${dinero(insumo!.precio, moneda)})`}
                  activo={guardarPrecio}
                  cambiar={setGuardarPrecio}
                />
              )}
            </div>
          ) : (
            <>
              <label className="block">
                <span className="mb-1.5 block text-sm font-medium text-stone-800">¿Cuánto pagaste?</span>
                <div className="flex items-center rounded-xl border border-stone-300 bg-white focus-within:border-marca-500 focus-within:ring-2 focus-within:ring-marca-500/30">
                  <span className="pl-4 text-2xl font-semibold text-stone-500">{simbolo}</span>
                  <input
                    inputMode="decimal"
                    value={monto}
                    onChange={(e) => setMonto(e.target.value)}
                    placeholder="0,00"
                    autoFocus={!gasto}
                    className="min-h-16 w-full rounded-xl bg-transparent px-3 text-3xl font-semibold tabular-nums text-stone-900 placeholder:text-stone-300 focus:outline-none"
                    aria-label="Monto pagado"
                  />
                </div>
              </label>
              {listaInsumos.length > 0 && (
                <div className="space-y-2">
                  <span className="block text-sm font-medium text-stone-800">O elige de la lista de precios</span>
                  <label className="flex items-center gap-2 rounded-xl border border-stone-300 bg-white px-3">
                    <IconoBuscar className="text-stone-500" />
                    <input
                      value={busqueda}
                      onChange={(e) => setBusqueda(e.target.value)}
                      placeholder="Cemento, fierro, albañil…"
                      className="min-h-12 w-full bg-transparent focus:outline-none"
                      aria-label="Buscar en la lista de precios"
                    />
                  </label>
                  <div className="flex flex-wrap gap-2">
                    {encontrados.map((i) => (
                      <button
                        key={i.id}
                        type="button"
                        onClick={() => elegirInsumo(i)}
                        className="min-h-11 rounded-full border border-stone-300 bg-white px-3 text-sm text-stone-800 hover:bg-stone-50 active:scale-[0.98]"
                      >
                        {i.nombre} · <span className="tabular-nums">{dinero(i.precio, moneda)}</span>
                        {i.unidad && ` / ${i.unidad}`}
                      </button>
                    ))}
                  </div>
                </div>
              )}
              {insumos.data && listaInsumos.length === 0 && usuario?.rol === "dueno" && (
                <p className="text-sm text-stone-600">
                  ¿Compras lo mismo seguido?{" "}
                  <Link to="/insumos" className="font-medium text-stone-900 underline">
                    Carga tus precios
                  </Link>{" "}
                  y aquí solo pondrás la cantidad.
                </p>
              )}
            </>
          )}

          <fieldset>
            <legend className="mb-1.5 text-sm font-medium text-stone-800">¿Qué es?</legend>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {ORDEN_TIPOS.map((t) => (
                <OpcionGrande key={t} activo={tipo === t} onClick={() => setTipo(t)}>
                  {TIPOS_GASTO[t]}
                </OpcionGrande>
              ))}
            </div>
          </fieldset>

          <Campo etiqueta="¿Para qué trabajo?">
            {partidas.isLoading ? (
              <div className="h-12 animate-pulse rounded-xl bg-stone-100" />
            ) : (
              <Selector
                value={partidaValida ?? ""}
                onChange={(e) => setPartidaId(e.target.value ? Number(e.target.value) : null)}
              >
                {!lista.some((p) => p.es_generales) && <option value="">Gastos generales</option>}
                {lista.map((p) => (
                  <option key={p.id} value={p.es_generales ? "" : p.id}>
                    {p.codigo ? `${p.codigo} · ` : ""}
                    {p.nombre}
                  </option>
                ))}
              </Selector>
            )}
          </Campo>
        </Tarjeta>

        <Tarjeta className="space-y-4">
          <Campo etiqueta="Nota (opcional)">
            <AreaTexto
              value={descripcion}
              onChange={(e) => setDescripcion(e.target.value)}
              placeholder={conInsumo ? "Se anota sola con el insumo y la cantidad" : "Cemento, 10 bolsas"}
            />
          </Campo>
          <Interruptor etiqueta="Tiene factura" activo={conFactura} cambiar={setConFactura} />
          {gasto?.foto && !foto && !quitarFoto ? (
            <div className="flex items-center gap-3 rounded-xl border border-stone-300 bg-white p-2">
              <img src={`/api/fotos/${gasto.foto}`} alt="Foto guardada" className="h-16 w-16 rounded-lg object-cover" />
              <span className="flex-1 text-sm text-stone-700">Foto guardada</span>
              <Boton type="button" variante="fantasma" onClick={() => setQuitarFoto(true)}>
                <IconoCerrar tamano={18} />
                Quitar
              </Boton>
            </div>
          ) : (
            <CampoFoto foto={foto} cambiar={setFoto} texto="Foto del comprobante" />
          )}
          <Campo etiqueta="Fecha">
            <Entrada type="date" value={dia} max={hoyISO()} onChange={(e) => setDia(e.target.value || hoyISO())} />
          </Campo>
        </Tarjeta>

        <MensajeError error={error} />
        <BarraGuardar>
          <Boton type="submit" grande className="w-full" disabled={enviando}>
            {enviando
              ? "Guardando…"
              : gasto
                ? `Guardar corrección ${valor > 0 ? dinero(valor, moneda) : ""}`
                : valor > 0
                  ? `Guardar ${dinero(valor, moneda)}`
                  : "Guardar gasto"}
          </Boton>
        </BarraGuardar>
      </form>
    </Marco>
  );
}

export function NuevoAvance() {
  const { obraId } = useParams();
  const navegar = useNavigate();
  const cliente = useQueryClient();
  const partidas = usePartidas(obraId);
  const [partidaId, setPartidaId] = useState<number | null>(null);
  const [porcentaje, setPorcentaje] = useState(0);
  const [nota, setNota] = useState("");
  const [foto, setFoto] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [enviando, setEnviando] = useState(false);

  const lista = (partidas.data ?? []).filter((p) => !p.es_generales);
  const elegida = lista.find((p) => p.id === partidaId);

  function elegir(p: Partida) {
    setPartidaId(p.id);
    setPorcentaje(Math.round(p.porcentaje_avance));
  }

  async function enviar(e: FormEvent) {
    e.preventDefault();
    if (!elegida) return;
    setEnviando(true);
    setError(null);
    try {
      const resultado = await registrar(
        `/api/partidas/${elegida.id}/avances`,
        { porcentaje, nota, foto_base64: foto },
        `Avance ${elegida.nombre}: ${porcentaje} %`,
      );
      cliente.invalidateQueries({ queryKey: ["partidas", obraId] });
      cliente.invalidateQueries({ queryKey: ["obras"] });
      avisar(resultado === "enviado" ? `Avance guardado · ${elegida.nombre} ${porcentaje} %` : "Guardado en el celular · se enviará solo");
      navegar(`/obras/${obraId}/hoy`);
    } catch (err) {
      setError(err);
    } finally {
      setEnviando(false);
    }
  }

  return (
    <Marco titulo="Nuevo avance" volver={`/obras/${obraId}/hoy`}>
      {partidas.isLoading && <Cargando />}
      <MensajeError error={partidas.error} reintentar={() => partidas.refetch()} />
      {partidas.data && lista.length === 0 && (
        <Tarjeta>
          <EstadoVacio
            icono={<IconoLadrillos tamano={28} />}
            texto="Esta obra todavía no tiene trabajos para registrar avance."
            accion={
              <BotonEnlace a={`/obras/${obraId}/hoy`} variante="secundario">
                Volver
              </BotonEnlace>
            }
          />
        </Tarjeta>
      )}
      {lista.length > 0 && (
        <form onSubmit={enviar} className="space-y-4">
          <Tarjeta className="space-y-2">
            <h2 className="text-sm font-medium text-stone-800">¿Qué trabajo avanzó?</h2>
            <div className="space-y-2">
              {lista.map((p) => {
                const activo = p.id === partidaId;
                return (
                  <button
                    key={p.id}
                    type="button"
                    aria-pressed={activo}
                    onClick={() => elegir(p)}
                    className={`flex min-h-14 w-full items-center justify-between gap-3 rounded-xl border px-3 text-left transition active:scale-[0.99] ${
                      activo ? "border-marca-600 bg-marca-50 ring-1 ring-marca-600" : "border-stone-300 bg-white hover:bg-stone-50"
                    }`}
                  >
                    <span className="min-w-0">
                      <span className="block truncate font-medium text-stone-900">{p.nombre}</span>
                      {p.fase && <span className="block truncate text-sm text-stone-600">{p.fase}</span>}
                    </span>
                    <span className="shrink-0 text-sm font-semibold tabular-nums text-stone-700">
                      {Math.round(p.porcentaje_avance)} %
                    </span>
                  </button>
                );
              })}
            </div>
          </Tarjeta>

          {elegida && (
            <Tarjeta className="space-y-4">
              <div className="text-center">
                <p className="text-sm text-stone-600">{elegida.nombre}</p>
                <p className="text-5xl font-semibold tracking-tight tabular-nums text-stone-900">{porcentaje} %</p>
                <p className="mt-1 text-sm tabular-nums text-stone-600">
                  Antes: {Math.round(elegida.porcentaje_avance)} % → Ahora: {porcentaje} %
                </p>
              </div>
              <input
                type="range"
                min={0}
                max={100}
                step={5}
                value={porcentaje}
                onChange={(e) => setPorcentaje(Number(e.target.value))}
                aria-label="Porcentaje de avance"
              />
              <div className="grid grid-cols-4 gap-2">
                {[25, 50, 75, 100].map((v) => (
                  <OpcionGrande key={v} activo={porcentaje === v} onClick={() => setPorcentaje(v)}>
                    {v} %
                  </OpcionGrande>
                ))}
              </div>
              <Campo etiqueta="Nota (opcional)">
                <AreaTexto value={nota} onChange={(e) => setNota(e.target.value)} placeholder="Muro del 2do piso" />
              </Campo>
              <CampoFoto foto={foto} cambiar={setFoto} texto="Foto del avance" />
            </Tarjeta>
          )}

          <MensajeError error={error} />
          <BarraGuardar>
            <Boton type="submit" grande className="w-full" disabled={!elegida || enviando}>
              {enviando ? "Guardando…" : elegida ? `Guardar avance ${porcentaje} %` : "Elige un trabajo"}
            </Boton>
          </BarraGuardar>
        </form>
      )}
    </Marco>
  );
}
