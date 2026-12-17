import { useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, descargar } from "../api";
import { cantidad, dinero, fecha } from "../formato";
import { TIPOS_GASTO, type FilaImportada, type ResultadoImportacion } from "../tipos";
import { Marco } from "../componentes/Marco";
import { IconoCheck, IconoDescargar, IconoSubir } from "../componentes/iconos";
import { avisar, Boton, MensajeError, Metrica, Pildora, Tarjeta } from "../componentes/ui";
import { useObra } from "./Hoy";

function leerBase64(archivo: File): Promise<string> {
  return new Promise((resolver, rechazar) => {
    const lector = new FileReader();
    lector.onload = () => resolver(String(lector.result).split(",").pop() ?? "");
    lector.onerror = () => rechazar(new Error("No se pudo leer el archivo"));
    lector.readAsDataURL(archivo);
  });
}

/** Subir muchos gastos de una vez desde un Excel: plantilla, vista previa y guardar. */
export function ImportarGastos() {
  const { obraId } = useParams();
  const obra = useObra(obraId);
  const navegar = useNavigate();
  const cliente = useQueryClient();
  const entrada = useRef<HTMLInputElement>(null);
  const [archivo, setArchivo] = useState<{ nombre: string; base64: string } | null>(null);
  const [previa, setPrevia] = useState<ResultadoImportacion | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const moneda = obra.data?.moneda ?? "Bs";
  const ruta = `/api/obras/${obraId}/gastos/importar`;

  async function bajarPlantilla() {
    setError(null);
    try {
      await descargar(`/api/obras/${obraId}/gastos/plantilla.xlsx`, `plantilla-gastos-${obra.data?.nombre ?? obraId}.xlsx`);
    } catch (e) {
      setError(e);
    }
  }

  async function elegir(elegido: File | undefined) {
    if (!elegido) return;
    setOcupado(true);
    setError(null);
    setPrevia(null);
    try {
      const base64 = await leerBase64(elegido);
      setArchivo({ nombre: elegido.name, base64 });
      setPrevia(await api<ResultadoImportacion>(ruta, "POST", { archivo_base64: base64, confirmar: false }));
    } catch (e) {
      setError(e);
    } finally {
      setOcupado(false);
      if (entrada.current) entrada.current.value = "";
    }
  }

  async function guardar() {
    if (!archivo) return;
    setOcupado(true);
    setError(null);
    try {
      const r = await api<ResultadoImportacion>(ruta, "POST", { archivo_base64: archivo.base64, confirmar: true });
      cliente.invalidateQueries();
      avisar(`${r.guardadas} gasto${r.guardadas === 1 ? "" : "s"} guardado${r.guardadas === 1 ? "" : "s"}`);
      navegar(`/obras/${obraId}/gastos`);
    } catch (e) {
      setError(e);
    } finally {
      setOcupado(false);
    }
  }

  const puedeGuardar = previa !== null && previa.nuevas > 0 && previa.con_errores === 0;

  return (
    <Marco titulo="Subir gastos desde Excel" volver={`/obras/${obraId}/gastos`} ancho>
      <Tarjeta className="space-y-3">
        <h2 className="font-semibold text-stone-900">1. Baja la plantilla y llénala</h2>
        <p className="text-sm text-stone-600">
          Una fila por gasto: fecha, trabajo, tipo, descripción, <strong>cantidad</strong>, unidad y{" "}
          <strong>precio unitario</strong>. El total sale solo (cantidad × precio unitario). También puedes subir un
          Excel de gastos descargado de esta app.
        </p>
        <Boton type="button" variante="secundario" onClick={bajarPlantilla}>
          <IconoDescargar />
          Bajar plantilla
        </Boton>
      </Tarjeta>

      <Tarjeta className="space-y-3">
        <h2 className="font-semibold text-stone-900">2. Sube el archivo</h2>
        <input
          ref={entrada}
          type="file"
          accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          className="hidden"
          onChange={(e) => elegir(e.target.files?.[0])}
        />
        <Boton type="button" onClick={() => entrada.current?.click()} disabled={ocupado}>
          <IconoSubir />
          {ocupado && !previa ? "Leyendo…" : archivo ? "Elegir otro archivo" : "Elegir archivo .xlsx"}
        </Boton>
        {archivo && <p className="text-sm text-stone-600">{archivo.nombre}</p>}
        <p className="text-sm text-stone-600">Primero verás una vista previa: nada se guarda hasta que confirmes.</p>
      </Tarjeta>

      <MensajeError error={error} />

      {previa && (
        <>
          <Tarjeta className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <Metrica etiqueta="Gastos nuevos" valor={String(previa.nuevas)} />
            <Metrica etiqueta="Total nuevo" valor={dinero(previa.total, moneda)} />
            <Metrica etiqueta="Con errores" valor={String(previa.con_errores)} />
            <Metrica etiqueta="Ya estaban" valor={String(previa.ya_importadas)} />
          </Tarjeta>

          {previa.con_errores > 0 && (
            <p className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
              Corrige las filas marcadas en tu Excel y vuelve a subirlo. No se guarda nada mientras haya errores.
            </p>
          )}

          <Tarjeta className="overflow-x-auto p-0">
            <table className="w-full text-sm">
              <thead className="bg-stone-50 text-left text-xs font-medium uppercase tracking-wider text-stone-600">
                <tr>
                  <th className="px-4 py-2.5">Fila</th>
                  <th className="px-3 py-2.5">Fecha</th>
                  <th className="px-3 py-2.5">Trabajo</th>
                  <th className="px-3 py-2.5">Tipo · descripción</th>
                  <th className="px-3 py-2.5 text-right">Cantidad × P. unit.</th>
                  <th className="px-4 py-2.5 text-right">Total</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {previa.filas.map((f) => (
                  <FilaPrevia key={f.fila} fila={f} moneda={moneda} />
                ))}
              </tbody>
            </table>
          </Tarjeta>

          <div className="sticky bottom-[4.5rem] z-10 -mx-4 bg-stone-50/95 px-4 pb-1 pt-3 backdrop-blur">
            <Boton type="button" grande className="w-full" onClick={guardar} disabled={!puedeGuardar || ocupado}>
              <IconoCheck />
              {ocupado
                ? "Guardando…"
                : previa.nuevas === 0
                  ? "No hay gastos nuevos"
                  : `Guardar ${previa.nuevas} gasto${previa.nuevas === 1 ? "" : "s"} · ${dinero(previa.total, moneda)}`}
            </Boton>
          </div>
        </>
      )}
    </Marco>
  );
}

function FilaPrevia({ fila: f, moneda }: { fila: FilaImportada; moneda: string }) {
  const conError = f.errores.length > 0 && !f.ya_importada;
  return (
    <>
      <tr className={conError ? "bg-red-50/60 text-stone-800" : f.ya_importada ? "text-stone-400" : "text-stone-800"}>
        <td className="px-4 py-2.5 tabular-nums">{f.fila}</td>
        <td className="whitespace-nowrap px-3 py-2.5 tabular-nums">{fecha(f.fecha)}</td>
        <td className="px-3 py-2.5">{f.partida_nombre || "—"}</td>
        <td className="max-w-xs px-3 py-2.5">
          <div className="truncate">
            {f.tipo ? TIPOS_GASTO[f.tipo] : "—"}
            {f.descripcion && ` · ${f.descripcion}`}
          </div>
          {f.ya_importada && <Pildora tono="neutro">Ya estaba</Pildora>}
        </td>
        <td className="whitespace-nowrap px-3 py-2.5 text-right tabular-nums">
          {f.cantidad != null ? `${cantidad(f.cantidad)} ${f.unidad}` : "—"} × {dinero(f.precio_unitario, moneda)}
        </td>
        <td className="whitespace-nowrap px-4 py-2.5 text-right font-medium tabular-nums text-stone-900">
          {dinero(f.monto, moneda)}
        </td>
      </tr>
      {conError && (
        <tr className="bg-red-50/60">
          <td />
          <td colSpan={5} className="px-3 pb-2.5 text-sm text-red-800">
            {f.errores.join(" · ")}
          </td>
        </tr>
      )}
    </>
  );
}
