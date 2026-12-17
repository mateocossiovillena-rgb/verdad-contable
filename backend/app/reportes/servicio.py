"""Lógica de los reportes: pedido de las 4 PM, webhook de Bird, carga a mano, análisis y vistas."""

import json
import logging
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import config
from app.modelos import AnalisisReporte, Empleado, PedidoReporte, RespuestaReporte, Usuario, WebhookVisto
from app.reportes import kpis
from app.reportes.analisis import analizar
from app.reportes.bird import Bird, BirdError

log = logging.getLogger("reportes")

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = [
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
]
SIN_PLAN = "todavía no tenemos tu plan, mándalo hoy"
TIPOS_CONTENIDO = (
    "text",
    "audio",
    "image",
    "video",
    "document",
    "sticker",
    "location",
    "contact_cards",
    "interactive_reply",
)
DIAS_POR_SEMANA = 6  # lunes a sábado


def zona() -> ZoneInfo:
    return ZoneInfo(config.ZONA_HORARIA)


def ahora() -> datetime:
    return datetime.now(zona())


def hoy() -> date:
    return ahora().date()


def normalizar_telefono(numero: str) -> str:
    """Deja solo '+' y dígitos, para comparar números sin espacios ni guiones."""
    limpio = "".join(c for c in numero if c.isdigit())
    return f"+{limpio}" if limpio else ""


def fecha_larga(d: date) -> str:
    return f"{DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]}"


def una_linea(texto: str, maximo: int = 700) -> str:
    """Meta no acepta saltos de línea ni tabulaciones dentro de una variable de plantilla."""
    limpio = re.sub(r"\s+", " ", texto).strip()
    return limpio if len(limpio) <= maximo else limpio[: maximo - 1].rstrip() + "…"


def lunes_de(d: date) -> date:
    return d - timedelta(days=d.weekday())


# ---------------------------------------------------------------- lectura de la base


def _mensajes(sesion: Session, empleado_id: int, fecha: date) -> list[RespuestaReporte]:
    return list(
        sesion.scalars(
            select(RespuestaReporte)
            .where(RespuestaReporte.empleado_id == empleado_id, RespuestaReporte.fecha_reporte == fecha)
            .order_by(RespuestaReporte.recibido_en, RespuestaReporte.id)
        )
    )


def _analisis(sesion: Session, empleado_id: int, fecha: date) -> AnalisisReporte | None:
    return sesion.scalar(
        select(AnalisisReporte).where(
            AnalisisReporte.empleado_id == empleado_id, AnalisisReporte.fecha_reporte == fecha
        )
    )


def _pedido(sesion: Session, empleado_id: int, fecha: date) -> PedidoReporte | None:
    return sesion.scalar(
        select(PedidoReporte).where(PedidoReporte.empleado_id == empleado_id, PedidoReporte.fecha == fecha)
    )


def texto_del_dia(sesion: Session, empleado_id: int, fecha: date) -> str:
    return "\n".join(m.texto for m in _mensajes(sesion, empleado_id, fecha) if m.texto)


def plan_para(sesion: Session, empleado: Empleado, fecha: date) -> str:
    """El plan que la persona mandó en su último reporte antes de `fecha` (lo que dijo que haría)."""
    fecha_ant = sesion.scalar(
        select(RespuestaReporte.fecha_reporte)
        .where(RespuestaReporte.empleado_id == empleado.id, RespuestaReporte.fecha_reporte < fecha)
        .order_by(RespuestaReporte.fecha_reporte.desc())
        .limit(1)
    )
    if fecha_ant is None:
        return SIN_PLAN
    analisis = _analisis(sesion, empleado.id, fecha_ant)
    if analisis:
        pasos = analisis.resultado.get("plan_manana") or []
        if pasos:
            return una_linea("; ".join(f"{i}) {p}" for i, p in enumerate(pasos, 1)))
    texto = texto_del_dia(sesion, empleado.id, fecha_ant)
    return una_linea(texto) if texto else SIN_PLAN


# ---------------------------------------------------------------------------- envío


def texto_pedido(nombre: str, fecha_txt: str, plan: str) -> str:
    # Mismo texto que la plantilla reporte_diario_tarde, para el modo "texto".
    return (
        f"Hola {nombre}, es hora de tu reporte de hoy, {fecha_txt}. Tu plan para hoy era: {plan}. "
        "Responde: 1) cuánto avanzaste en cada punto y, si algo no se cumplió, por qué; "
        "2) tu plan para mañana: dónde va la gente, qué actividad, qué avance, qué compras, "
        "servicios y contactos."
    )


def enviar_pedidos(
    sesion: Session, empleados: list[Empleado], bird: Bird | None = None, forzar: bool = False
) -> list[dict]:
    """Manda el pedido de reporte de hoy a cada empleado activo de la lista."""
    bird = bird or Bird()
    dia = hoy()
    resultados = []
    for emp in empleados:
        if not emp.activo:
            continue
        pedido = _pedido(sesion, emp.id, dia)
        if pedido and not forzar:
            resultados.append({"empleado": emp.nombre, "estado": "ya_enviado"})
            continue
        plan = plan_para(sesion, emp, dia)
        clave = f"reporte-diario/{dia.isoformat()}/{emp.telefono}"
        referencia = f"reporte-{dia.isoformat()}"
        try:
            if config.MODO_ENVIO == "texto":
                r = bird.enviar_texto(emp.telefono, texto_pedido(emp.nombre, fecha_larga(dia), plan), clave, referencia)
            else:
                r = bird.enviar_plantilla(
                    emp.telefono, {"nombre": emp.nombre, "fecha": fecha_larga(dia), "plan": plan}, clave, referencia
                )
            estado, mid, error = r.get("status", "accepted"), r.get("id"), None
        except BirdError as e:
            estado, mid, error = "error", None, str(e)
            log.error("No se pudo enviar a %s: %s", emp.nombre, e)
        if pedido is None:
            pedido = PedidoReporte(empleado_id=emp.id, fecha=dia)
            sesion.add(pedido)
        pedido.plan_enviado, pedido.bird_message_id, pedido.estado, pedido.error = plan, mid, estado, error
        sesion.commit()
        resultados.append({"empleado": emp.nombre, "estado": estado, "error": error})
    return resultados


# --------------------------------------------------------------------------- webhook


def _marcar_webhook(sesion: Session, webhook_id: str, tipo: str) -> bool:
    if sesion.get(WebhookVisto, webhook_id) is not None:
        return False
    sesion.add(WebhookVisto(webhook_id=webhook_id, tipo=tipo[:60]))
    try:
        sesion.flush()
    except IntegrityError:  # dos entregas iguales al mismo tiempo
        sesion.rollback()
        return False
    return True


def procesar_evento(sesion: Session, webhook_id: str, evento: dict) -> str:
    tipo = str(evento.get("type", ""))
    if not _marcar_webhook(sesion, webhook_id, tipo):
        return "duplicado"
    datos = evento.get("data") or {}
    resultado = "ignorado"  # tipos nuevos o que no usamos: se aceptan sin error
    if tipo == "whatsapp.received":
        resultado = _guardar_recibido(sesion, webhook_id, evento, datos)
    elif tipo in ("whatsapp.sent", "whatsapp.delivered", "whatsapp.read", "whatsapp.failed", "whatsapp.rejected"):
        mid = datos.get("whatsapp_id")
        pedido = sesion.scalar(select(PedidoReporte).where(PedidoReporte.bird_message_id == mid)) if mid else None
        if pedido:
            pedido.estado = tipo.split(".", 1)[1]
            error = datos.get("last_error") or datos.get("error")
            if error:
                pedido.error = json.dumps(error, ensure_ascii=False)
        resultado = "estado_actualizado"
    sesion.commit()
    return resultado


def _guardar_recibido(sesion: Session, webhook_id: str, evento: dict, datos: dict) -> str:
    telefono = normalizar_telefono((datos.get("from") or {}).get("phone_number") or "")
    emp = sesion.scalar(select(Empleado).where(Empleado.telefono == telefono)) if telefono else None
    if emp is None:
        log.info("Mensaje de un número que no es de ningún empleado: %s", telefono or "(sin número)")
        return "numero_desconocido"

    tipo_contenido = next((k for k in TIPOS_CONTENIDO if datos.get(k)), "otro")
    if tipo_contenido == "text":
        texto = (datos.get("text") or {}).get("body") or ""
    elif tipo_contenido == "interactive_reply":
        texto = json.dumps(datos["interactive_reply"], ensure_ascii=False)
    else:
        contenido = datos.get(tipo_contenido)
        caption = contenido.get("caption") if isinstance(contenido, dict) else None
        texto = f"[{tipo_contenido}]" + (f" {caption}" if caption else "")

    marca = evento.get("timestamp")
    try:
        recibido = datetime.fromisoformat(marca.replace("Z", "+00:00")).astimezone(zona()) if marca else ahora()
    except ValueError:
        recibido = ahora()
    # La respuesta pertenece al último pedido mandado (aunque llegue pasada la medianoche).
    ultimo_pedido = sesion.scalar(
        select(PedidoReporte.fecha)
        .where(PedidoReporte.empleado_id == emp.id, PedidoReporte.fecha <= recibido.date())
        .order_by(PedidoReporte.fecha.desc())
        .limit(1)
    )
    fecha_reporte = ultimo_pedido if ultimo_pedido and (recibido.date() - ultimo_pedido).days <= 1 else recibido.date()
    sesion.add(
        RespuestaReporte(
            empleado_id=emp.id,
            fecha_reporte=fecha_reporte,
            origen="whatsapp",
            tipo=tipo_contenido,
            texto=texto,
            webhook_id=webhook_id,
            recibido_en=recibido,
        )
    )
    return "respuesta_guardada"


# ------------------------------------------------------------------------ carga manual


def guardar_manual(sesion: Session, empleado: Empleado, fecha: date, texto: str) -> RespuestaReporte:
    respuesta = RespuestaReporte(
        empleado_id=empleado.id,
        fecha_reporte=fecha,
        origen="manual",
        tipo="text",
        texto=texto.strip(),
        recibido_en=ahora(),
    )
    sesion.add(respuesta)
    sesion.commit()
    return respuesta


# --------------------------------------------------------------------------- análisis


def analizar_dia(
    sesion: Session, empleados: list[Empleado], fecha: date, rehacer: bool = False, cliente=None
) -> list[dict]:
    """Analiza el reporte de `fecha` de cada empleado que respondió. Un error con uno no frena al resto."""
    hechos = []
    pautas_por_dueno: dict[int, str] = {}
    for emp in empleados:
        reporte = texto_del_dia(sesion, emp.id, fecha)
        if not reporte:
            continue
        existente = _analisis(sesion, emp.id, fecha)
        if existente and not rehacer:
            continue
        pedido = _pedido(sesion, emp.id, fecha)
        plan = pedido.plan_enviado if pedido else plan_para(sesion, emp, fecha)
        if emp.dueno_id not in pautas_por_dueno:
            dueno = sesion.get(Usuario, emp.dueno_id)
            pautas_por_dueno[emp.dueno_id] = dueno.pautas_reportes if dueno else ""
        try:
            resultado = analizar(
                emp.nombre,
                emp.rol,
                fecha,
                plan if plan != SIN_PLAN else None,
                reporte,
                pautas_por_dueno[emp.dueno_id],
                cliente=cliente,
            )
        except Exception as e:  # noqa: BLE001 - se anota y se sigue con la siguiente persona
            log.error("Falló el análisis de %s del %s: %s", emp.nombre, fecha, e)
            hechos.append({"empleado": emp.nombre, "estado": "error", "error": str(e)[:300]})
            continue
        if existente:
            existente.resultado = resultado
            existente.creado_en = datetime.now(zona())
        else:
            sesion.add(AnalisisReporte(empleado_id=emp.id, fecha_reporte=fecha, resultado=resultado))
        sesion.commit()
        hechos.append({"empleado": emp.nombre, "estado": "analizado"})
    return hechos


# ----------------------------------------------------------------------------- vistas


def dia_de(sesion: Session, emp: Empleado, fecha: date) -> dict:
    mensajes = _mensajes(sesion, emp.id, fecha)
    analisis = _analisis(sesion, emp.id, fecha)
    pedido = _pedido(sesion, emp.id, fecha)
    c = kpis.del_analisis(analisis.resultado) if analisis else None
    return {
        "fecha": fecha,
        "pedido_estado": pedido.estado if pedido else None,
        "plan_de_hoy": pedido.plan_enviado if pedido else None,
        "mensajes": [
            {"origen": m.origen, "tipo": m.tipo, "texto": m.texto, "recibido_en": m.recibido_en} for m in mensajes
        ],
        "respondio": bool(mensajes),
        "analisis": analisis.resultado if analisis else None,
        "cumplimiento_pct": c.porcentaje if c else None,
        "pasos": c.pasos if c else 0,
        "puntos": c.puntos if c else 0.0,
        "problemas_sin_avisar": c.problemas_sin_avisar if c else None,
    }


def semana_de(sesion: Session, emp: Empleado, lunes: date) -> tuple[dict, list[dict]]:
    """Resumen de la semana (lunes a sábado) y el detalle de cada día."""
    limite = hoy()
    dias = [dia_de(sesion, emp, lunes + timedelta(days=i)) for i in range(DIAS_POR_SEMANA)]
    analizados = [
        kpis.Cumplimiento(d["pasos"], d["puntos"], d["problemas_sin_avisar"] or 0)
        for d in dias
        if d["analisis"] is not None
    ]
    total = kpis.sumar(analizados)
    resumen = {
        "cumplimiento_pct": total.porcentaje,
        "pasos": total.pasos,
        "puntos": total.puntos,
        "problemas_sin_avisar": total.problemas_sin_avisar,
        "dias_reportados": sum(1 for d in dias if d["respondio"]),
        "dias_habiles": sum(1 for d in dias if d["fecha"] <= limite),
        "dias": [
            {"fecha": d["fecha"], "respondio": d["respondio"], "cumplimiento_pct": d["cumplimiento_pct"]} for d in dias
        ],
    }
    return resumen, dias
