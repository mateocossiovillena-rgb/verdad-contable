"""Tareas diarias: pedido de reporte a HORA_ENVIO y análisis 10 minutos después de HORA_LIMITE.

Corre dentro del mismo proceso que la API (por eso el servidor tiene un solo proceso de uvicorn).
Solo se prende con REPORTES_ACTIVO=true.
"""

import logging
from datetime import datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import select

from app import config
from app.db import FabricaSesion
from app.modelos import Empleado
from app.reportes import servicio

log = logging.getLogger("programador")


def _activos(sesion) -> list[Empleado]:
    return list(sesion.scalars(select(Empleado).where(Empleado.activo.is_(True)).order_by(Empleado.id)))


def tarea_pedir() -> None:
    with FabricaSesion() as sesion:
        resultados = servicio.enviar_pedidos(sesion, _activos(sesion))
    log.info("Pedidos de reporte: %s", resultados)


def tarea_analizar() -> None:
    if not config.ANALISIS_ACTIVO:
        log.info("Análisis apagado (ANALISIS_ACTIVO=false).")
        return
    with FabricaSesion() as sesion:
        resultados = servicio.analizar_dia(sesion, _activos(sesion), servicio.hoy())
    log.info("Análisis del día: %s", resultados)


def _hora(texto: str) -> tuple[int, int]:
    h, m = texto.strip().split(":")
    return int(h), int(m)


def crear() -> BackgroundScheduler:
    zona = servicio.zona()
    programador = BackgroundScheduler(timezone=zona)
    h, m = _hora(config.HORA_ENVIO)
    programador.add_job(
        tarea_pedir, "cron", day_of_week=config.DIAS_ENVIO, hour=h, minute=m, id="pedir", misfire_grace_time=1800
    )
    h, m = _hora(config.HORA_LIMITE)
    analisis = datetime(2000, 1, 1, h, m) + timedelta(minutes=10)
    programador.add_job(
        tarea_analizar,
        "cron",
        day_of_week=config.DIAS_ENVIO,
        hour=analisis.hour,
        minute=analisis.minute,
        id="analizar",
        misfire_grace_time=3600,
    )
    return programador
