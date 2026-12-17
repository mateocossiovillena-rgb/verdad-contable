import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState, type FormEvent } from "react";
import { api } from "../api";
import { bs, fechaCorta, leerMonto } from "../formato";
import { useSesion } from "../sesion";
import { TIPOS_INSUMO, type Insumo, type TipoInsumo } from "../tipos";
import { Marco } from "../componentes/Marco";
import { IconoBuscar, IconoCerrar, IconoInsumos, IconoLapiz, IconoMas } from "../componentes/iconos";
import {
  AreaTexto,
  avisar,
  Boton,
  BotonIcono,
  Campo,
  Cargando,
  Entrada,
  EstadoVacio,
  MensajeError,
  OpcionGrande,
  Tarjeta,
} from "../componentes/ui";

export function useInsumos() {
  return useQuery({ queryKey: ["insumos"], queryFn: () => api<Insumo[]>("/api/insumos"), staleTime: 5 * 60_000 });
}

/** Sin tildes ni mayúsculas, para buscar "cemento" y encontrar "Cemento IP-30". */
export function normalizar(texto: string): string {
  return texto.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().trim();
}

export function filtrarInsumos(lista: Insumo[], busqueda: string): Insumo[] {
  const palabras = normalizar(busqueda).split(/\s+/).filter(Boolean);
  if (palabras.length === 0) return lista;
  return lista.filter((i) => {
    const texto = normalizar(`${i.nombre} ${i.proveedor} ${i.unidad}`);
    return palabras.every((p) => texto.includes(p));
  });
}

const UNIDADES = ["bolsa", "pza", "m", "m²", "m³", "kg", "qq", "barra", "lt", "día", "viaje", "glb"];
const ORDEN_TIPOS: TipoInsumo[] = ["material", "mano_obra", "subcontrato", "transporte"];

/** Lista de materiales, mano de obra y servicios con su precio. El dueño la llena; el encargado la consulta. */
export function Insumos() {
  const { usuario } = useSesion();
  const esDueno = usuario?.rol === "dueno";
  const insumos = useInsumos();
  const [busqueda, setBusqueda] = useState("");
  const [editando, setEditando] = useState<number | "nuevo" | null>(null);
  const [pegando, setPegando] = useState(false);
  const lista = insumos.data ?? [];
  const visibles = useMemo(() => filtrarInsumos(lista, busqueda), [lista, busqueda]);

  return (
    <Marco titulo="Precios de insumos">
      <p className="text-sm text-stone-600">
        {esDueno
          ? "Anota aquí lo que compras y pagas seguido (cemento, fierro, jornal del albañil…) con su precio. Al registrar un gasto lo eliges de la lista y solo pones la cantidad."
          : "Precios que cargó el dueño. Al registrar un gasto puedes elegir de esta lista."}
      </p>

      {esDueno && editando !== "nuevo" && !pegando && (
        <div className="grid grid-cols-2 gap-2">
          <Boton onClick={() => setEditando("nuevo")}>
            <IconoMas />
            Agregar insumo
          </Boton>
          <Boton variante="secundario" onClick={() => setPegando(true)}>
            Pegar desde Excel
          </Boton>
        </div>
      )}
      {editando === "nuevo" && <FormInsumo cerrar={() => setEditando(null)} />}
      {pegando && <PegarDesdeExcel cerrar={() => setPegando(false)} />}

      {lista.length > 0 && (
        <label className="flex items-center gap-2 rounded-xl border border-stone-300 bg-white px-3 focus-within:border-marca-500 focus-within:ring-2 focus-within:ring-marca-500/30">
          <IconoBuscar className="text-stone-500" />
          <input
            value={busqueda}
            onChange={(e) => setBusqueda(e.target.value)}
            placeholder={`Buscar entre ${lista.length} insumos`}
            className="min-h-12 w-full bg-transparent focus:outline-none"
            aria-label="Buscar insumo"
          />
        </label>
      )}

      {insumos.isLoading && <Cargando />}
      <MensajeError error={insumos.error} reintentar={() => insumos.refetch()} />
      {insumos.data && lista.length === 0 && editando !== "nuevo" && !pegando && (
        <Tarjeta>
          <EstadoVacio
            icono={<IconoInsumos tamano={28} />}
            texto={esDueno ? "Todavía no hay insumos. Agrega el primero o pega tu lista de Excel." : "El dueño todavía no cargó precios."}
          />
        </Tarjeta>
      )}

      {visibles.length > 0 && (
        <Tarjeta className="p-0">
          <ul className="divide-y divide-stone-100">
            {visibles.map((i) =>
              editando === i.id ? (
                <li key={i.id} className="p-3">
                  <FormInsumo insumo={i} cerrar={() => setEditando(null)} />
                </li>
              ) : (
                <li key={i.id} className="flex items-center gap-3 px-4 py-3">
                  <div className="min-w-0 flex-1">
                    <div className="truncate font-medium text-stone-900">{i.nombre}</div>
                    <div className="truncate text-sm text-stone-600">
                      {i.proveedor || TIPOS_INSUMO[i.tipo]} · {fechaCorta(i.actualizado_en)}
                    </div>
                  </div>
                  <div className="shrink-0 text-right">
                    <div className="font-semibold tabular-nums text-stone-900">{bs(i.precio)}</div>
                    {i.unidad && <div className="text-sm text-stone-600">por {i.unidad}</div>}
                  </div>
                  {esDueno && (
                    <BotonIcono titulo={`Cambiar ${i.nombre}`} onClick={() => setEditando(i.id)}>
                      <IconoLapiz />
                    </BotonIcono>
                  )}
                </li>
              ),
            )}
          </ul>
        </Tarjeta>
      )}
      {lista.length > 0 && visibles.length === 0 && (
        <p className="text-center text-sm text-stone-600">Nada coincide con «{busqueda}».</p>
      )}
    </Marco>
  );
}

function FormInsumo({ insumo, cerrar }: { insumo?: Insumo; cerrar: () => void }) {
  const cliente = useQueryClient();
  const [nombre, setNombre] = useState(insumo?.nombre ?? "");
  const [unidad, setUnidad] = useState(insumo?.unidad ?? "");
  const [precio, setPrecio] = useState(insumo ? String(insumo.precio).replace(".", ",") : "");
  const [tipo, setTipo] = useState<TipoInsumo>(insumo?.tipo ?? "material");
  const [proveedor, setProveedor] = useState(insumo?.proveedor ?? "");
  const [confirmarQuitar, setConfirmarQuitar] = useState(false);

  const guardar = useMutation({
    mutationFn: () =>
      api<Insumo>(insumo ? `/api/insumos/${insumo.id}` : "/api/insumos", insumo ? "PUT" : "POST", {
        nombre,
        unidad,
        precio: leerMonto(precio),
        tipo,
        proveedor,
      }),
    onSuccess: (i) => {
      cliente.invalidateQueries({ queryKey: ["insumos"] });
      avisar(insumo ? `«${i.nombre}» actualizado` : `«${i.nombre}» agregado`);
      cerrar();
    },
  });
  const quitar = useMutation({
    mutationFn: () => api(`/api/insumos/${insumo!.id}`, "DELETE"),
    onSuccess: () => {
      cliente.invalidateQueries({ queryKey: ["insumos"] });
      avisar(`«${insumo!.nombre}» quitado de la lista`);
      cerrar();
    },
  });

  function enviar(e: FormEvent) {
    e.preventDefault();
    guardar.mutate();
  }

  return (
    <form onSubmit={enviar} className={insumo ? "space-y-3" : "space-y-3 rounded-2xl border border-stone-200 bg-white p-4"}>
      <div className="flex items-center justify-between">
        <h2 className="font-semibold text-stone-900">{insumo ? "Cambiar insumo" : "Nuevo insumo"}</h2>
        <BotonIcono titulo="Cerrar" onClick={cerrar}>
          <IconoCerrar />
        </BotonIcono>
      </div>
      <Campo etiqueta="Nombre">
        <Entrada value={nombre} onChange={(e) => setNombre(e.target.value)} placeholder="Cemento IP-30" required autoFocus />
      </Campo>
      <div className="grid grid-cols-2 gap-3">
        <Campo etiqueta="Precio (Bs)">
          <Entrada inputMode="decimal" value={precio} onChange={(e) => setPrecio(e.target.value)} placeholder="0,00" required className="tabular-nums" />
        </Campo>
        <Campo etiqueta="Por cada (unidad)">
          <Entrada value={unidad} onChange={(e) => setUnidad(e.target.value)} placeholder="bolsa" list="unidades-insumo" />
        </Campo>
      </div>
      <datalist id="unidades-insumo">
        {UNIDADES.map((u) => (
          <option key={u} value={u} />
        ))}
      </datalist>
      <fieldset>
        <legend className="mb-1.5 text-sm font-medium text-stone-800">Qué es</legend>
        <div className="grid grid-cols-2 gap-2">
          {ORDEN_TIPOS.map((t) => (
            <OpcionGrande key={t} activo={tipo === t} onClick={() => setTipo(t)}>
              {TIPOS_INSUMO[t]}
            </OpcionGrande>
          ))}
        </div>
      </fieldset>
      <Campo etiqueta="Dónde se compra (opcional)">
        <Entrada value={proveedor} onChange={(e) => setProveedor(e.target.value)} placeholder="Ferretería El Constructor" />
      </Campo>
      <MensajeError error={guardar.error ?? quitar.error} />
      <div className="flex flex-wrap gap-2">
        <Boton type="submit" disabled={guardar.isPending}>
          {guardar.isPending ? "Guardando…" : "Guardar"}
        </Boton>
        {insumo &&
          (confirmarQuitar ? (
            <Boton type="button" variante="peligro" onClick={() => quitar.mutate()} disabled={quitar.isPending}>
              Sí, quitar de la lista
            </Boton>
          ) : (
            <Boton type="button" variante="fantasma" onClick={() => setConfirmarQuitar(true)}>
              Quitar
            </Boton>
          ))}
      </div>
    </form>
  );
}

interface FilaPegada {
  nombre: string;
  unidad: string;
  precio: string | null;
  proveedor: string;
  error?: string;
}

/**
 * Lee lo copiado de Excel: una fila por insumo y columnas Nombre, Unidad, Precio y (opcional) Dónde se compra.
 * Si la primera fila es de títulos se salta. También acepta columnas separadas por ";".
 */
export function leerPegado(texto: string): FilaPegada[] {
  const filas: FilaPegada[] = [];
  for (const linea of texto.split(/\r?\n/)) {
    if (!linea.trim()) continue;
    const celdas = (linea.includes("\t") ? linea.split("\t") : linea.split(";")).map((c) => c.trim());
    const [nombre = "", unidad = "", precioTexto = "", proveedor = ""] = celdas;
    const precio = leerMonto(precioTexto.replace(/^(bs\.?|\$us)\s*/i, ""));
    const valido = precio !== null && !Number.isNaN(Number(precio)) && Number(precio) >= 0;
    if (filas.length === 0 && !valido && /nombre|insumo|material|descrip/i.test(nombre)) continue;
    filas.push({
      nombre,
      unidad,
      precio: valido ? precio : null,
      proveedor,
      error: !nombre ? "Falta el nombre" : !valido ? "Precio no válido" : undefined,
    });
  }
  return filas;
}

function PegarDesdeExcel({ cerrar }: { cerrar: () => void }) {
  const cliente = useQueryClient();
  const [texto, setTexto] = useState("");
  const [tipo, setTipo] = useState<TipoInsumo>("material");
  const filas = useMemo(() => leerPegado(texto), [texto]);
  const buenas = filas.filter((f) => !f.error);
  const malas = filas.filter((f) => f.error);

  const cargar = useMutation({
    mutationFn: () =>
      api<{ nuevos: number; actualizados: number }>("/api/insumos/varios", "POST", {
        insumos: buenas.map((f) => ({ nombre: f.nombre, unidad: f.unidad, precio: f.precio, proveedor: f.proveedor, tipo })),
      }),
    onSuccess: (r) => {
      cliente.invalidateQueries({ queryKey: ["insumos"] });
      avisar(`${r.nuevos} nuevos · ${r.actualizados} con precio actualizado`);
      cerrar();
    },
  });

  return (
    <Tarjeta className="space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="font-semibold text-stone-900">Pegar desde Excel</h2>
        <BotonIcono titulo="Cerrar" onClick={cerrar}>
          <IconoCerrar />
        </BotonIcono>
      </div>
      <ol className="list-decimal space-y-1 pl-5 text-sm text-stone-700">
        <li>
          En Excel, deja las columnas en este orden: <b>Nombre</b>, <b>Unidad</b>, <b>Precio</b> y, si quieres, <b>Dónde se compra</b>.
        </li>
        <li>Selecciona las filas, cópialas (Ctrl + C) y pégalas abajo (Ctrl + V).</li>
        <li>Si un nombre ya está en tu lista, solo se cambia su precio.</li>
      </ol>
      <AreaTexto
        value={texto}
        onChange={(e) => setTexto(e.target.value)}
        rows={6}
        placeholder={"Cemento IP-30\tbolsa\t55\nFierro de 1/2\tbarra\t68\nArena fina\tm³\t120"}
        className="font-mono text-sm"
        aria-label="Lista pegada desde Excel"
      />
      <fieldset>
        <legend className="mb-1.5 text-sm font-medium text-stone-800">Todo lo pegado es</legend>
        <div className="grid grid-cols-2 gap-2">
          {ORDEN_TIPOS.map((t) => (
            <OpcionGrande key={t} activo={tipo === t} onClick={() => setTipo(t)}>
              {TIPOS_INSUMO[t]}
            </OpcionGrande>
          ))}
        </div>
      </fieldset>
      {filas.length > 0 && (
        <div className="space-y-1 text-sm">
          <p className="font-medium text-stone-900">
            {buenas.length} listos para cargar{malas.length > 0 && ` · ${malas.length} con problemas (no se cargan)`}
          </p>
          <ul className="max-h-48 overflow-auto rounded-xl border border-stone-200">
            {filas.slice(0, 200).map((f, n) => (
              <li key={n} className={`flex justify-between gap-2 px-3 py-1.5 ${f.error ? "bg-red-50 text-red-800" : "text-stone-800"}`}>
                <span className="truncate">{f.nombre || "(sin nombre)"}</span>
                <span className="shrink-0 tabular-nums">
                  {f.error ?? `${bs(Number(f.precio))}${f.unidad ? ` / ${f.unidad}` : ""}`}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
      <MensajeError error={cargar.error} />
      <Boton onClick={() => cargar.mutate()} disabled={buenas.length === 0 || cargar.isPending} className="w-full">
        {cargar.isPending ? "Cargando…" : `Cargar ${buenas.length} insumos`}
      </Boton>
    </Tarjeta>
  );
}
