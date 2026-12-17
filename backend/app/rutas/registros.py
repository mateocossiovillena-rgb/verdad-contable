"""Lo que se registra en obra: gastos (también desde Excel) y avances."""

import base64
import binascii
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Path, Response, status
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config, gastos_excel, servicios
from app.db import obtener_sesion
from app.esquemas import (
    Anulacion,
    AvanceEntrada,
    AvanceSalida,
    Dia,
    FilaImportada,
    GastoEdicion,
    GastoEntrada,
    GastoSalida,
    ImportarGastosEntrada,
    ResultadoImportacion,
    TipoGasto,
)
from app.modelos import ROL_DUENO, Avance, Gasto, Insumo, Partida, Usuario, ahora
from app.rutas.insumos import insumo_visible
from app.seguridad import obra_propia, obra_visible, partida_visible, solo_dueno, usuario_actual

rutas = APIRouter(prefix="/api", tags=["registros"])
TIPO_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _gasto_salida(sesion: Session, gasto: Gasto) -> GastoSalida:
    return GastoSalida.model_validate(servicios.gastos_con_nombres(sesion, [gasto])[0])


# --- Gastos ---


@rutas.post("/obras/{obra_id}/gastos", response_model=GastoSalida, status_code=status.HTTP_201_CREATED)
def registrar_gasto(
    obra_id: int,
    datos: GastoEntrada,
    response: Response,
    usuario: Usuario = Depends(usuario_actual),
    sesion: Session = Depends(obtener_sesion),
):
    obra = obra_visible(sesion, usuario, obra_id)
    if datos.id_cliente:
        repetido = sesion.scalar(select(Gasto).where(Gasto.id_cliente == datos.id_cliente))
        if repetido is not None:
            if repetido.obra_id != obra_id:
                raise HTTPException(status.HTTP_409_CONFLICT, "Registro duplicado")
            response.status_code = status.HTTP_200_OK
            return _gasto_salida(sesion, repetido)
    fecha = _fecha_valida(datos.fecha)
    partida = _partida_del_gasto(sesion, obra, datos.partida_id)
    insumo = _insumo_del_gasto(sesion, usuario, datos)
    gasto = Gasto(
        obra_id=obra_id,
        partida_id=partida.id,
        fecha=fecha,
        monto=datos.monto,
        cantidad=datos.cantidad,
        unidad=datos.unidad.strip(),
        precio_unitario=datos.precio_unitario,
        tipo=datos.tipo,
        descripcion=datos.descripcion.strip(),
        con_factura=datos.con_factura,
        foto=servicios.guardar_foto(datos.foto_base64),
        usuario_id=usuario.id,
        id_cliente=datos.id_cliente,
        insumo_id=insumo.id if insumo else None,
    )
    sesion.add(gasto)
    sesion.commit()
    return _gasto_salida(sesion, gasto)


def _fecha_valida(fecha: date | None) -> date:
    fecha = fecha or servicios.hoy()
    if fecha > servicios.hoy():
        raise HTTPException(422, "No se pueden registrar gastos de días futuros")
    return fecha


def _partida_del_gasto(sesion: Session, obra, partida_id: int | None) -> Partida:
    if partida_id is None:
        return servicios.partida_generales(sesion, obra)
    partida = sesion.get(Partida, partida_id)
    if partida is None or partida.obra_id != obra.id:
        raise HTTPException(422, "Ese trabajo no es de esta obra")
    return partida


def _insumo_del_gasto(sesion: Session, usuario: Usuario, datos: GastoEntrada) -> Insumo | None:
    """El insumo elegido (de la lista del dueño). Si se pidió, guarda el precio pagado en la lista."""
    if datos.insumo_id is None:
        return None
    insumo = insumo_visible(sesion, usuario, datos.insumo_id)
    if datos.actualizar_precio and datos.precio_unitario is not None and insumo.precio != datos.precio_unitario:
        insumo.precio = datos.precio_unitario
        insumo.actualizado_en = ahora()
    return insumo


def _gasto_editable(sesion: Session, usuario: Usuario, gasto_id: int) -> Gasto:
    """El dueño corrige cualquier gasto de sus obras; el encargado, solo los que registró él."""
    gasto = sesion.get(Gasto, gasto_id)
    if gasto is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gasto no encontrado")
    obra_visible(sesion, usuario, gasto.obra_id)
    if usuario.rol != ROL_DUENO and gasto.usuario_id != usuario.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Solo puedes corregir los gastos que registraste tú")
    return gasto


@rutas.get("/gastos/{gasto_id}", response_model=GastoSalida)
def ver_gasto(gasto_id: int, usuario: Usuario = Depends(usuario_actual), sesion: Session = Depends(obtener_sesion)):
    return _gasto_salida(sesion, _gasto_editable(sesion, usuario, gasto_id))


@rutas.put("/gastos/{gasto_id}", response_model=GastoSalida)
def corregir_gasto(
    gasto_id: int,
    datos: GastoEdicion,
    usuario: Usuario = Depends(usuario_actual),
    sesion: Session = Depends(obtener_sesion),
):
    gasto = _gasto_editable(sesion, usuario, gasto_id)
    if gasto.anulado:
        raise HTTPException(status.HTTP_409_CONFLICT, "El gasto está anulado; no se puede corregir")
    obra = obra_visible(sesion, usuario, gasto.obra_id)
    fecha = _fecha_valida(datos.fecha or gasto.fecha)
    partida = _partida_del_gasto(sesion, obra, datos.partida_id)
    insumo = _insumo_del_gasto(sesion, usuario, datos)
    gasto.fecha = fecha
    gasto.partida_id = partida.id
    gasto.monto = datos.monto
    gasto.cantidad = datos.cantidad
    gasto.unidad = datos.unidad.strip()
    gasto.precio_unitario = datos.precio_unitario
    gasto.tipo = datos.tipo
    gasto.descripcion = datos.descripcion.strip()
    gasto.con_factura = datos.con_factura
    gasto.insumo_id = insumo.id if insumo else None
    if datos.foto_base64:
        gasto.foto = servicios.guardar_foto(datos.foto_base64)
    elif datos.quitar_foto:
        gasto.foto = None
    gasto.editado_en = ahora()
    gasto.editado_por = usuario.id
    sesion.commit()
    return _gasto_salida(sesion, gasto)


def _filtrar_gastos(
    sesion: Session,
    obra_id: int,
    desde: date | None,
    hasta: date | None,
    partida_id: int | None,
    tipo: str | None,
    sin_factura: bool,
    incluir_anulados: bool,
) -> list[Gasto]:
    consulta = select(Gasto).where(Gasto.obra_id == obra_id)
    if desde:
        consulta = consulta.where(Gasto.fecha >= desde)
    if hasta:
        consulta = consulta.where(Gasto.fecha <= hasta)
    if partida_id:
        consulta = consulta.where(Gasto.partida_id == partida_id)
    if tipo:
        consulta = consulta.where(Gasto.tipo == tipo)
    if sin_factura:
        consulta = consulta.where(Gasto.con_factura.is_(False))
    if not incluir_anulados:
        consulta = consulta.where(Gasto.anulado.is_(False))
    return list(sesion.scalars(consulta.order_by(Gasto.fecha.desc(), Gasto.id.desc())))


@rutas.get("/obras/{obra_id}/gastos", response_model=list[GastoSalida])
def listar_gastos(
    obra_id: int,
    desde: date | None = None,
    hasta: date | None = None,
    partida_id: int | None = None,
    tipo: TipoGasto | None = None,
    sin_factura: bool = False,
    incluir_anulados: bool = False,
    dueno: Usuario = Depends(solo_dueno),
    sesion: Session = Depends(obtener_sesion),
):
    obra_propia(sesion, dueno, obra_id)
    gastos = _filtrar_gastos(sesion, obra_id, desde, hasta, partida_id, tipo, sin_factura, incluir_anulados)
    return servicios.gastos_con_nombres(sesion, gastos)


@rutas.get("/obras/{obra_id}/gastos.xlsx")
def exportar_gastos(
    obra_id: int,
    desde: date | None = None,
    hasta: date | None = None,
    partida_id: int | None = None,
    tipo: TipoGasto | None = None,
    sin_factura: bool = False,
    dueno: Usuario = Depends(solo_dueno),
    sesion: Session = Depends(obtener_sesion),
):
    obra = obra_propia(sesion, dueno, obra_id)
    gastos = servicios.gastos_con_nombres(
        sesion, _filtrar_gastos(sesion, obra_id, desde, hasta, partida_id, tipo, sin_factura, False)
    )
    archivo = gastos_excel.exportar(gastos, obra.moneda)
    nombre = f"gastos-obra-{obra.id}-{servicios.hoy().isoformat()}.xlsx"
    return _descarga(archivo, nombre)


def _descarga(archivo, nombre: str) -> StreamingResponse:
    return StreamingResponse(
        archivo,
        media_type=TIPO_XLSX,
        headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
    )


@rutas.get("/obras/{obra_id}/gastos/plantilla.xlsx")
def plantilla_gastos(obra_id: int, dueno: Usuario = Depends(solo_dueno), sesion: Session = Depends(obtener_sesion)):
    obra = obra_propia(sesion, dueno, obra_id)
    servicios.partida_generales(sesion, obra)
    sesion.commit()
    archivo = gastos_excel.plantilla(servicios.partidas_de_obra(sesion, obra_id), obra.moneda)
    return _descarga(archivo, f"plantilla-gastos-obra-{obra.id}.xlsx")


@rutas.post("/obras/{obra_id}/gastos/importar", response_model=ResultadoImportacion)
def importar_gastos(
    obra_id: int,
    datos: ImportarGastosEntrada,
    dueno: Usuario = Depends(solo_dueno),
    sesion: Session = Depends(obtener_sesion),
):
    """Vista previa (confirmar=False) o guardado (confirmar=True) de los gastos de un Excel."""
    obra = obra_propia(sesion, dueno, obra_id)
    try:
        contenido = base64.b64decode(datos.archivo_base64.split(",")[-1], validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(422, "El archivo no se pudo leer") from None
    if len(contenido) > 5 * 1024 * 1024:
        raise HTTPException(413, "El archivo pesa más de 5 MB")
    generales = servicios.partida_generales(sesion, obra)
    try:
        filas = gastos_excel.leer(contenido, servicios.partidas_de_obra(sesion, obra_id), generales, servicios.hoy())
    except gastos_excel.ArchivoInvalido as error:
        raise HTTPException(422, str(error)) from None
    if not filas:
        raise HTTPException(422, "El archivo no tiene gastos (la primera fila son los títulos)")

    ids = [f.id_cliente for f in filas]
    existentes = set(sesion.scalars(select(Gasto.id_cliente).where(Gasto.id_cliente.in_(ids))))
    for f in filas:
        f.ya_importada = f.id_cliente in existentes
    nuevas = [f for f in filas if not f.ya_importada]
    con_errores = [f for f in nuevas if f.errores]

    guardadas = 0
    if datos.confirmar:
        if con_errores:
            raise HTTPException(422, f"Corrige las {len(con_errores)} fila(s) con errores y vuelve a subir el archivo")
        for f in nuevas:
            sesion.add(
                Gasto(
                    obra_id=obra_id,
                    partida_id=f.partida.id,
                    fecha=f.fecha,
                    monto=f.monto,
                    cantidad=f.cantidad,
                    unidad=f.unidad,
                    precio_unitario=f.precio_unitario,
                    tipo=f.tipo,
                    descripcion=f.descripcion,
                    con_factura=f.con_factura,
                    usuario_id=dueno.id,
                    id_cliente=f.id_cliente,
                )
            )
        guardadas = len(nuevas)
    sesion.commit()
    return ResultadoImportacion(
        filas=[
            FilaImportada(
                fila=f.fila,
                fecha=f.fecha,
                partida_nombre=f.partida_nombre,
                tipo=f.tipo,
                descripcion=f.descripcion,
                cantidad=None if f.cantidad is None else float(f.cantidad),
                unidad=f.unidad,
                precio_unitario=f.precio_unitario,
                monto=f.monto,
                con_factura=f.con_factura,
                errores=f.errores,
                ya_importada=f.ya_importada,
            )
            for f in filas
        ],
        nuevas=len(nuevas),
        ya_importadas=len(filas) - len(nuevas),
        con_errores=len(con_errores),
        total=sum((f.monto or 0 for f in nuevas), start=0),
        guardadas=guardadas,
    )


@rutas.post("/gastos/{gasto_id}/anular", response_model=GastoSalida)
def anular_gasto(
    gasto_id: int, datos: Anulacion, dueno: Usuario = Depends(solo_dueno), sesion: Session = Depends(obtener_sesion)
):
    gasto = sesion.get(Gasto, gasto_id)
    if gasto is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gasto no encontrado")
    obra_propia(sesion, dueno, gasto.obra_id)
    if gasto.anulado:
        raise HTTPException(status.HTTP_409_CONFLICT, "El gasto ya estaba anulado")
    gasto.anulado = True
    gasto.motivo_anulacion = datos.motivo.strip()
    gasto.anulado_por = dueno.id
    sesion.commit()
    return _gasto_salida(sesion, gasto)


# --- Avances ---


@rutas.post("/partidas/{partida_id}/avances", response_model=AvanceSalida, status_code=status.HTTP_201_CREATED)
def registrar_avance(
    partida_id: int,
    datos: AvanceEntrada,
    response: Response,
    usuario: Usuario = Depends(usuario_actual),
    sesion: Session = Depends(obtener_sesion),
):
    partida = partida_visible(sesion, usuario, partida_id)
    if partida.es_generales:
        raise HTTPException(422, "Los gastos generales no tienen avance físico")
    if datos.id_cliente:
        repetido = sesion.scalar(select(Avance).where(Avance.id_cliente == datos.id_cliente))
        if repetido is not None:
            if repetido.partida_id != partida_id:
                raise HTTPException(status.HTTP_409_CONFLICT, "Registro duplicado")
            response.status_code = status.HTTP_200_OK
            return repetido
    fecha = datos.fecha or servicios.hoy()
    if fecha > servicios.hoy():
        raise HTTPException(422, "No se puede registrar avance de días futuros")
    avance = Avance(
        partida_id=partida_id,
        fecha=fecha,
        porcentaje=datos.porcentaje,
        nota=datos.nota.strip(),
        foto=servicios.guardar_foto(datos.foto_base64),
        usuario_id=usuario.id,
        id_cliente=datos.id_cliente,
    )
    sesion.add(avance)
    sesion.commit()
    return avance


@rutas.get("/partidas/{partida_id}/avances", response_model=list[AvanceSalida])
def historial_avances(
    partida_id: int, usuario: Usuario = Depends(usuario_actual), sesion: Session = Depends(obtener_sesion)
):
    partida_visible(sesion, usuario, partida_id)
    return list(
        sesion.scalars(
            select(Avance).where(Avance.partida_id == partida_id).order_by(Avance.fecha.desc(), Avance.id.desc())
        )
    )


# --- Día ---


@rutas.get("/obras/{obra_id}/dia", response_model=Dia)
def ver_dia(
    obra_id: int,
    fecha: date | None = None,
    usuario: Usuario = Depends(usuario_actual),
    sesion: Session = Depends(obtener_sesion),
):
    obra_visible(sesion, usuario, obra_id)
    fecha = fecha or servicios.hoy()
    gastos = list(
        sesion.scalars(
            select(Gasto)
            .where(Gasto.obra_id == obra_id, Gasto.fecha == fecha, Gasto.anulado.is_(False))
            .order_by(Gasto.creado_en)
        )
    )
    return Dia(
        obra_id=obra_id,
        fecha=fecha,
        gastos=[GastoSalida.model_validate(g) for g in servicios.gastos_con_nombres(sesion, gastos)],
        total_dia=servicios.gastado_en(sesion, obra_id, fecha),
        acumulado=servicios.gastado_hasta(sesion, obra_id, fecha),
    )


# --- Fotos ---


@rutas.get("/fotos/{nombre}")
def ver_foto(nombre: str = Path(pattern=r"^[0-9a-f]{32}\.(jpg|png|webp)$")):
    # Los nombres son aleatorios (128 bits), así que no se pueden adivinar.
    ruta = config.CARPETA_FOTOS / nombre
    if not ruta.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Foto no encontrada")
    return FileResponse(ruta, headers={"Cache-Control": "private, max-age=31536000, immutable"})
