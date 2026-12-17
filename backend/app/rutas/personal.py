"""Pestaña Personal: reportes diarios de cada empleado y su cumplimiento del plan (solo el dueño).

También el webhook de Bird, que es público pero exige la firma de Bird.
"""

import json
import logging
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import config
from app.db import obtener_sesion
from app.esquemas import (
    DetalleEmpleado,
    DiaEmpleado,
    DiaPersonal,
    EmpleadoEntrada,
    EmpleadoSalida,
    PautasReportes,
    ReporteManualEntrada,
    ResultadoAccion,
    SemanaEmpleado,
    SemanaPersonal,
)
from app.modelos import Empleado, Usuario
from app.reportes import kpis, servicio
from app.reportes.analisis import PAUTAS_POR_DEFECTO
from app.reportes.firma import FirmaInvalida, verificar
from app.seguridad import solo_dueno

log = logging.getLogger("personal")

rutas = APIRouter(prefix="/api/personal", tags=["personal"])
webhooks = APIRouter(tags=["webhooks"])

TAMANO_MAX_WEBHOOK = 256 * 1024


def _empleados(sesion: Session, dueno: Usuario, solo_activos: bool = False) -> list[Empleado]:
    consulta = select(Empleado).where(Empleado.dueno_id == dueno.id)
    if solo_activos:
        consulta = consulta.where(Empleado.activo.is_(True))
    return list(sesion.scalars(consulta.order_by(Empleado.nombre, Empleado.id)))


def _empleado_propio(sesion: Session, dueno: Usuario, empleado_id: int) -> Empleado:
    emp = sesion.get(Empleado, empleado_id)
    if emp is None or emp.dueno_id != dueno.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Empleado no encontrado")
    return emp


def _no_futuro(fecha: date) -> None:
    if fecha > servicio.hoy():
        raise HTTPException(422, "La fecha no puede ser futura")


def _semana(sesion: Session, emp: Empleado, lunes: date) -> tuple[SemanaEmpleado, list[dict]]:
    resumen, dias = servicio.semana_de(sesion, emp, lunes)
    return SemanaEmpleado(empleado=EmpleadoSalida.model_validate(emp), **resumen), dias


# ------------------------------------------------------------------------ empleados


@rutas.get("/empleados", response_model=list[EmpleadoSalida])
def listar_empleados(dueno: Usuario = Depends(solo_dueno), sesion: Session = Depends(obtener_sesion)):
    return _empleados(sesion, dueno)


def _guardar_empleado(sesion: Session, emp: Empleado) -> Empleado:
    try:
        sesion.commit()
    except IntegrityError:
        sesion.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Ese teléfono ya está registrado") from None
    sesion.refresh(emp)
    return emp


@rutas.post("/empleados", response_model=EmpleadoSalida, status_code=status.HTTP_201_CREATED)
def crear_empleado(
    datos: EmpleadoEntrada, dueno: Usuario = Depends(solo_dueno), sesion: Session = Depends(obtener_sesion)
):
    emp = Empleado(dueno_id=dueno.id, **datos.model_dump())
    sesion.add(emp)
    return _guardar_empleado(sesion, emp)


@rutas.put("/empleados/{empleado_id}", response_model=EmpleadoSalida)
def editar_empleado(
    empleado_id: int,
    datos: EmpleadoEntrada,
    dueno: Usuario = Depends(solo_dueno),
    sesion: Session = Depends(obtener_sesion),
):
    emp = _empleado_propio(sesion, dueno, empleado_id)
    for campo, valor in datos.model_dump().items():
        setattr(emp, campo, valor)
    return _guardar_empleado(sesion, emp)


@rutas.delete("/empleados/{empleado_id}", status_code=status.HTTP_204_NO_CONTENT)
def borrar_empleado(empleado_id: int, dueno: Usuario = Depends(solo_dueno), sesion: Session = Depends(obtener_sesion)):
    """Borra al empleado y todos sus reportes. Para conservarlos, mejor desactivarlo."""
    sesion.delete(_empleado_propio(sesion, dueno, empleado_id))
    sesion.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --------------------------------------------------------------------------- vistas


@rutas.get("/semana", response_model=SemanaPersonal)
def ver_semana(
    desde: date | None = None, dueno: Usuario = Depends(solo_dueno), sesion: Session = Depends(obtener_sesion)
):
    lunes = servicio.lunes_de(desde or servicio.hoy())
    filas = [_semana(sesion, emp, lunes)[0] for emp in _empleados(sesion, dueno, solo_activos=True)]
    equipo = kpis.sumar([kpis.Cumplimiento(f.pasos, f.puntos, f.problemas_sin_avisar) for f in filas])
    return SemanaPersonal(
        desde=lunes,
        hasta=lunes + timedelta(days=servicio.DIAS_POR_SEMANA - 1),
        cumplimiento_equipo=equipo.porcentaje,
        empleados=filas,
    )


@rutas.get("/dia", response_model=DiaPersonal)
def ver_dia(fecha: date | None = None, dueno: Usuario = Depends(solo_dueno), sesion: Session = Depends(obtener_sesion)):
    fecha = fecha or servicio.hoy()
    return DiaPersonal(
        fecha=fecha,
        analisis_activo=config.ANALISIS_ACTIVO,
        empleados=[
            DiaEmpleado(empleado=EmpleadoSalida.model_validate(emp), dia=servicio.dia_de(sesion, emp, fecha))
            for emp in _empleados(sesion, dueno, solo_activos=True)
        ],
    )


@rutas.get("/empleados/{empleado_id}", response_model=DetalleEmpleado)
def ver_empleado(
    empleado_id: int,
    desde: date | None = None,
    dueno: Usuario = Depends(solo_dueno),
    sesion: Session = Depends(obtener_sesion),
):
    emp = _empleado_propio(sesion, dueno, empleado_id)
    semana, dias = _semana(sesion, emp, servicio.lunes_de(desde or servicio.hoy()))
    return DetalleEmpleado(semana=semana, dias=dias, analisis_activo=config.ANALISIS_ACTIVO)


# -------------------------------------------------------------------------- acciones


@rutas.post("/empleados/{empleado_id}/reportes", status_code=status.HTTP_201_CREATED)
def cargar_reporte(
    empleado_id: int,
    datos: ReporteManualEntrada,
    dueno: Usuario = Depends(solo_dueno),
    sesion: Session = Depends(obtener_sesion),
):
    """Reporte pasado a mano (por ejemplo, copiado de WhatsApp). Se suma a los mensajes de ese día."""
    emp = _empleado_propio(sesion, dueno, empleado_id)
    _no_futuro(datos.fecha)
    servicio.guardar_manual(sesion, emp, datos.fecha, datos.texto)
    return {"guardado": True}


@rutas.post("/analizar", response_model=list[ResultadoAccion])
def analizar(
    fecha: date | None = None, dueno: Usuario = Depends(solo_dueno), sesion: Session = Depends(obtener_sesion)
):
    """Analiza (o vuelve a analizar) con Claude los reportes de ese día."""
    if not config.ANALISIS_ACTIVO:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "El análisis con Claude está apagado. Se prende en el servidor con ANALISIS_ACTIVO=true.",
        )
    fecha = fecha or servicio.hoy()
    _no_futuro(fecha)
    return servicio.analizar_dia(sesion, _empleados(sesion, dueno, solo_activos=True), fecha, rehacer=True)


@rutas.post("/pedir", response_model=list[ResultadoAccion])
def pedir_reportes(
    empleado_id: int | None = None,
    forzar: bool = False,
    dueno: Usuario = Depends(solo_dueno),
    sesion: Session = Depends(obtener_sesion),
):
    """Manda ahora el pedido de reporte de hoy por WhatsApp (con DRY_RUN no sale nada)."""
    empleados = (
        [_empleado_propio(sesion, dueno, empleado_id)]
        if empleado_id is not None
        else _empleados(sesion, dueno, solo_activos=True)
    )
    return servicio.enviar_pedidos(sesion, empleados, forzar=forzar)


@rutas.get("/pautas", response_model=PautasReportes)
def ver_pautas(dueno: Usuario = Depends(solo_dueno)):
    return PautasReportes(texto=dueno.pautas_reportes or PAUTAS_POR_DEFECTO)


@rutas.put("/pautas", response_model=PautasReportes)
def guardar_pautas(
    datos: PautasReportes, dueno: Usuario = Depends(solo_dueno), sesion: Session = Depends(obtener_sesion)
):
    dueno.pautas_reportes = datos.texto.strip()
    sesion.commit()
    return PautasReportes(texto=dueno.pautas_reportes or PAUTAS_POR_DEFECTO)


# --------------------------------------------------------------------- webhook de Bird


@webhooks.post("/webhooks/bird")
async def webhook_bird(request: Request, sesion: Session = Depends(obtener_sesion)):
    if not config.BIRD_WEBHOOK_SECRET:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Webhook sin configurar")
    cuerpo = await request.body()
    if len(cuerpo) > TAMANO_MAX_WEBHOOK:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Demasiado grande")
    try:
        webhook_id = verificar(config.BIRD_WEBHOOK_SECRET, request.headers, cuerpo)
        evento = json.loads(cuerpo)
    except FirmaInvalida as e:
        log.warning("Webhook rechazado: %s", e)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Firma inválida") from None
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "JSON inválido") from None
    if not isinstance(evento, dict):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "JSON inválido")
    return {"resultado": servicio.procesar_evento(sesion, webhook_id, evento)}
