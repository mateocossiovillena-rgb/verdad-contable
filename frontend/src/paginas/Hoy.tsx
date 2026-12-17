import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { api } from "../api";
import { bs, cantidad, fecha, hoyISO } from "../formato";
import { useSesion } from "../sesion";
import { TIPOS_GASTO, type Dia, type Obra } from "../tipos";
import { Marco } from "../componentes/Marco";
import { IconoBillete, IconoLadrillos, IconoRecibo } from "../componentes/iconos";
import { BotonEnlace, Cargando, EstadoVacio, MensajeError, Metrica, Tarjeta } from "../componentes/ui";

export function useObra(obraId: string | undefined) {
  return useQuery({ queryKey: ["obra", obraId], queryFn: () => api<Obra>(`/api/obras/${obraId}`) });
}

function consultaDia(obraId: string | undefined, dia: string) {
  return { queryKey: ["dia", obraId, dia], queryFn: () => api<Dia>(`/api/obras/${obraId}/dia?fecha=${dia}`) };
}

export function useDia(obraId: string | undefined, dia: string) {
  return useQuery(consultaDia(obraId, dia));
}

/** Pantalla principal del encargado: total de hoy y botones grandes. */
export function Hoy() {
  const { obraId } = useParams();
  const { usuario } = useSesion();
  const obra = useObra(obraId);
  const dia = useDia(obraId, hoyISO());
  const volver = usuario?.rol === "dueno" ? `/obras/${obraId}` : undefined;

  return (
    <Marco titulo={obra.data?.nombre ?? "Obra"} volver={volver}>
      {dia.isLoading && <Cargando filas={1} />}
      <MensajeError error={dia.error} reintentar={() => dia.refetch()} />
      {dia.data && (
        <Tarjeta className="space-y-3">
          <Metrica
            etiqueta={`Gastado hoy · ${fecha(hoyISO())}`}
            valor={bs(dia.data.total_dia)}
            detalle={`Acumulado de la obra: ${bs(dia.data.acumulado)}`}
            grande
          />
        </Tarjeta>
      )}

      <div className="grid grid-cols-2 gap-4">
        <BotonEnlace a={`/obras/${obraId}/gasto`} grande className="h-28 flex-col">
          <IconoBillete tamano={30} />
          Gasto
        </BotonEnlace>
        <BotonEnlace a={`/obras/${obraId}/avance`} variante="secundario" grande className="h-28 flex-col border-2 border-stone-800">
          <IconoLadrillos tamano={30} />
          Avance
        </BotonEnlace>
      </div>

      {dia.data && (
        <Tarjeta>
          <h2 className="mb-1 font-semibold text-stone-900">Gastos de hoy</h2>
          {dia.data.gastos.length === 0 ? (
            <EstadoVacio icono={<IconoRecibo tamano={28} />} texto="Todavía no hay gastos hoy." />
          ) : (
            <ListaGastosDia dia={dia.data} />
          )}
        </Tarjeta>
      )}
    </Marco>
  );
}

export function ListaGastosDia({ dia }: { dia: Dia }) {
  return (
    <ul className="divide-y divide-stone-100">
      {dia.gastos.map((g) => (
        <li key={g.id} className="flex items-center justify-between gap-3 py-2.5">
          <div className="min-w-0">
            <div className="truncate font-medium text-stone-900">{g.descripcion || TIPOS_GASTO[g.tipo]}</div>
            <div className="text-sm text-stone-600">
              {g.cantidad != null && g.precio_unitario != null && (
                <span className="tabular-nums">
                  {cantidad(g.cantidad)} {g.unidad} × {bs(g.precio_unitario)} ·{" "}
                </span>
              )}
              {TIPOS_GASTO[g.tipo]} · {g.partida_nombre}
              {!g.con_factura && " · sin factura"}
              {g.foto && (
                <>
                  {" · "}
                  <a href={`/api/fotos/${g.foto}`} target="_blank" rel="noreferrer" className="font-medium text-stone-900 underline">
                    foto
                  </a>
                </>
              )}
            </div>
          </div>
          <div className="shrink-0 font-semibold tabular-nums text-stone-900">{bs(g.monto)}</div>
        </li>
      ))}
    </ul>
  );
}
