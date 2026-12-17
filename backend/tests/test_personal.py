"""Pestaña Personal: empleados, pedido por WhatsApp (en seco), webhook de Bird, carga a mano, análisis y KPIs."""

import json
import time
from datetime import datetime
from types import SimpleNamespace

import pytest

from app import config
from app.reportes import analisis as modulo_analisis
from app.reportes import bird as modulo_bird
from app.reportes import kpis, programador, servicio
from app.reportes.firma import FirmaInvalida, firmar, verificar
from tests.conftest import cabecera
from tests.test_api import crear_encargado

SECRETO = "whsec_" + "c2VjcmV0by1kZS1wcnVlYmEtcGFyYS1iaXJk"  # base64 de un texto de prueba
# Miércoles 16 de diciembre de 2026, 4:30 PM en La Paz.
AHORA = datetime(2026, 12, 16, 16, 30, tzinfo=servicio.zona())


@pytest.fixture(autouse=True)
def ajustes(monkeypatch):
    monkeypatch.setattr(servicio, "ahora", lambda: AHORA)
    monkeypatch.setattr(config, "DRY_RUN", True)
    monkeypatch.setattr(config, "MODO_ENVIO", "plantilla")
    monkeypatch.setattr(config, "BIRD_WEBHOOK_SECRET", SECRETO)
    monkeypatch.setattr(config, "ANALISIS_ACTIVO", False)


def crear_empleado(cliente, dueno, nombre="Fernando", telefono="+591 70000011", rol="albañilería"):
    r = cliente.post(
        "/api/personal/empleados", json={"nombre": nombre, "telefono": telefono, "rol": rol}, headers=dueno
    )
    assert r.status_code == 201, r.text
    return r.json()


def post_firmado(cliente, evento: dict, webhook_id: str, secreto: str = SECRETO):
    cuerpo = json.dumps(evento).encode()
    ts = str(int(time.time()))
    headers = {
        "webhook-id": webhook_id,
        "webhook-timestamp": ts,
        "webhook-signature": firmar(secreto, webhook_id, ts, cuerpo),
        "content-type": "application/json",
    }
    return cliente.post("/webhooks/bird", content=cuerpo, headers=headers)


def recibido(telefono: str, texto: str, cuando: str = "2026-12-16T20:20:00Z") -> dict:
    return {
        "type": "whatsapp.received",
        "timestamp": cuando,
        "data": {
            "whatsapp_id": "wam_in",
            "direction": "inbound",
            "from": {"phone_number": telefono},
            "to": {"phone_number": "+59162110808"},
            "text": {"body": texto},
        },
    }


class ClaudeFalso:
    """Imita client.beta.messages.create y devuelve un análisis fijo."""

    def __init__(self, salida: dict):
        self.salida = salida
        self.llamadas: list[dict] = []
        self.beta = SimpleNamespace(messages=self)

    def create(self, **kw):
        self.llamadas.append(kw)
        return SimpleNamespace(
            stop_reason="end_turn", content=[SimpleNamespace(type="text", text=json.dumps(self.salida))]
        )


ANALISIS = {
    "resumen": "Avanzó el revoque, la lluvia frenó la compra.",
    "pasos_planificados": [
        {"paso": "revoque muro norte", "cumplido": "si", "motivo": ""},
        {"paso": "comprar cemento", "cumplido": "parcial", "motivo": "lluvia"},
        {"paso": "llamar al plomero", "cumplido": "no", "motivo": "no contestó"},
        {"paso": "limpieza", "cumplido": "sin_info", "motivo": ""},
    ],
    "plan_manana": ["terminar revoque", "comprar cemento"],
    "problemas": [
        {"descripcion": "lluvia", "cliente_informado": "no"},
        {"descripcion": "falta diésel", "cliente_informado": "si"},
    ],
    "avance_obra_porcentaje": None,
    "cumple_pautas": True,
    "intervencion": "Fernando, el plomero tiene que quedar resuelto mañana.",
}


# ------------------------------------------------------------------------------ firma y KPIs


def test_firma():
    cuerpo = b'{"a":1}'
    ts = str(int(time.time()))
    sig = firmar(SECRETO, "msg_1", ts, cuerpo)
    headers = {"webhook-id": "msg_1", "webhook-timestamp": ts, "webhook-signature": "v1,otra " + sig}
    assert verificar(SECRETO, headers, cuerpo) == "msg_1"
    for malo in ({"webhook-signature": sig.replace("v1,", "v1,A")}, {"webhook-timestamp": str(int(ts) - 600)}):
        with pytest.raises(FirmaInvalida):
            verificar(SECRETO, {**headers, **malo}, cuerpo)
    with pytest.raises(FirmaInvalida):
        verificar(SECRETO, {"webhook-id": "x"}, cuerpo)


def test_kpis_dia_y_semana():
    dia = kpis.del_analisis(ANALISIS)
    # si (1) + parcial (0,5) + no (0) de 3 pasos con información; sin_info no cuenta.
    assert (dia.pasos, dia.puntos, dia.porcentaje, dia.problemas_sin_avisar) == (3, 1.5, 50, 1)
    otro = kpis.Cumplimiento(pasos=1, puntos=1.0, problemas_sin_avisar=0)
    semana = kpis.sumar([dia, otro])
    assert (semana.pasos, semana.puntos, semana.porcentaje) == (4, 2.5, 62)
    assert kpis.del_analisis({}).porcentaje is None
    assert kpis.sumar([]).porcentaje is None


# ---------------------------------------------------------------------- empleados y permisos


def test_empleados_y_permisos(cliente, dueno):
    emp = crear_empleado(cliente, dueno, telefono="70000011")
    assert emp["telefono"] == "+59170000011"  # 8 dígitos = celular boliviano
    r = cliente.post("/api/personal/empleados", json={"nombre": "Otro", "telefono": "+591 7000-0011"}, headers=dueno)
    assert r.status_code == 409
    r = cliente.post("/api/personal/empleados", json={"nombre": "X", "telefono": "123"}, headers=dueno)
    assert r.status_code == 422

    r = cliente.put(
        f"/api/personal/empleados/{emp['id']}",
        json={"nombre": "Fernando R.", "telefono": "+59170000011", "rol": "obra", "activo": False},
        headers=dueno,
    )
    assert r.status_code == 200 and r.json()["activo"] is False
    assert [e["nombre"] for e in cliente.get("/api/personal/empleados", headers=dueno).json()] == ["Fernando R."]
    # Un empleado inactivo no aparece en la semana.
    assert cliente.get("/api/personal/semana", headers=dueno).json()["empleados"] == []

    # Otro dueño no ve ni toca a los empleados ajenos.
    r = cliente.post("/api/sesion/registro", json={"nombre": "Beto", "correo": "beto@obra.bo", "clave": "clave-segura"})
    otro = cabecera(r.json()["token"])
    assert cliente.get("/api/personal/empleados", headers=otro).json() == []
    assert cliente.get(f"/api/personal/empleados/{emp['id']}", headers=otro).status_code == 404
    assert cliente.delete(f"/api/personal/empleados/{emp['id']}", headers=otro).status_code == 404

    # El encargado no entra a la pestaña Personal.
    encargado = crear_encargado(cliente, dueno, [])
    for ruta in ("/api/personal/empleados", "/api/personal/semana", "/api/personal/dia", "/api/personal/pautas"):
        assert cliente.get(ruta, headers=encargado).status_code == 403
    assert cliente.get("/api/personal/semana").status_code == 401


def test_pautas(cliente, dueno):
    assert "4 PM" in cliente.get("/api/personal/pautas", headers=dueno).json()["texto"]  # pautas por defecto
    r = cliente.put("/api/personal/pautas", json={"texto": "  Reportar antes de las 5.  "}, headers=dueno)
    assert r.json()["texto"] == "Reportar antes de las 5."
    assert cliente.get("/api/personal/pautas", headers=dueno).json()["texto"] == "Reportar antes de las 5."


# ------------------------------------------------------------------- pedido y webhook de Bird


def test_pedido_en_seco_y_webhook(cliente, dueno, monkeypatch):
    enviados = []
    monkeypatch.setattr(
        modulo_bird.Bird,
        "_post",
        lambda self, ruta, cuerpo, clave: (
            enviados.append((cuerpo, clave)) or {"id": f"wam_{len(enviados)}", "status": "accepted"}
        ),
    )
    fernando = crear_empleado(cliente, dueno)
    crear_empleado(cliente, dueno, "Luis", "+59170000012", "servicios")

    r = cliente.post("/api/personal/pedir", headers=dueno)
    assert r.status_code == 200 and {x["estado"] for x in r.json()} == {"accepted"}
    cuerpo, clave = enviados[0]
    assert cuerpo["template"]["slug"] == "reporte_diario_tarde"
    assert cuerpo["template"]["parameters"]["fecha"] == "miércoles 16 de diciembre"
    assert cuerpo["template"]["parameters"]["plan"] == servicio.SIN_PLAN
    assert clave == f"reporte-diario/2026-12-16/{cuerpo['to']}"
    # No se manda dos veces el mismo día, salvo que se fuerce.
    assert {x["estado"] for x in cliente.post("/api/personal/pedir", headers=dueno).json()} == {"ya_enviado"}
    r = cliente.post(f"/api/personal/pedir?empleado_id={fernando['id']}&forzar=true", headers=dueno)
    assert len(r.json()) == 1 and len(enviados) == 3

    # Fernando responde; Bird reintenta la misma entrega (se ignora).
    texto = "Hoy: revoque muro norte 80%.\nMañana: 1) terminar revoque 2) comprar cemento"
    assert post_firmado(cliente, recibido("+59170000011", texto), "msg_a").json()["resultado"] == "respuesta_guardada"
    assert post_firmado(cliente, recibido("+59170000011", texto), "msg_a").json()["resultado"] == "duplicado"
    assert post_firmado(cliente, recibido("+59179999999", "hola"), "msg_b").json()["resultado"] == "numero_desconocido"
    # Un audio se guarda como [audio].
    audio = recibido("+59170000012", "")
    audio["data"] = {**audio["data"], "text": None, "audio": {"url": "x"}}
    assert post_firmado(cliente, audio, "msg_c").json()["resultado"] == "respuesta_guardada"
    # Estado de entrega del pedido (el último pedido de Fernando es wam_3).
    entregado = {"type": "whatsapp.delivered", "data": {"whatsapp_id": "wam_3"}}
    assert post_firmado(cliente, entregado, "msg_d").json()["resultado"] == "estado_actualizado"
    assert post_firmado(cliente, {"type": "otra.cosa"}, "msg_e").json()["resultado"] == "ignorado"

    # Firma mala, otro secreto o sin secreto configurado.
    malo = cliente.post(
        "/webhooks/bird",
        content=b"{}",
        headers={"webhook-id": "x", "webhook-timestamp": "1", "webhook-signature": "v1,A"},
    )
    assert malo.status_code == 400
    assert post_firmado(cliente, recibido("+59170000011", "x"), "msg_f", "whsec_b3Rybw==").status_code == 400
    monkeypatch.setattr(config, "BIRD_WEBHOOK_SECRET", "")
    assert post_firmado(cliente, recibido("+59170000011", "x"), "msg_g").status_code == 503

    dia = cliente.get("/api/personal/dia?fecha=2026-12-16", headers=dueno).json()
    por_nombre = {e["empleado"]["nombre"]: e["dia"] for e in dia["empleados"]}
    assert por_nombre["Fernando"]["pedido_estado"] == "delivered"
    assert por_nombre["Fernando"]["respondio"] is True
    assert [m["texto"] for m in por_nombre["Fernando"]["mensajes"]] == [texto]
    assert por_nombre["Luis"]["mensajes"][0]["texto"] == "[audio]"
    assert por_nombre["Fernando"]["cumplimiento_pct"] is None  # todavía sin análisis


def test_modo_texto(cliente, dueno, monkeypatch):
    enviados = []
    monkeypatch.setattr(
        modulo_bird.Bird, "_post", lambda self, ruta, cuerpo, clave: enviados.append(cuerpo) or {"id": "w1"}
    )
    monkeypatch.setattr(config, "MODO_ENVIO", "texto")
    crear_empleado(cliente, dueno, "Luis", "+59170000012")
    cliente.post("/api/personal/pedir", headers=dueno)
    assert enviados[0]["text"]["body"].startswith("Hola Luis, es hora de tu reporte de hoy, miércoles 16")


def test_dry_run_no_llama_a_bird(monkeypatch):
    def prohibido(*_a, **_k):
        raise AssertionError("con DRY_RUN no se llama a Bird")

    r = modulo_bird.Bird(cliente_http=SimpleNamespace(post=prohibido)).enviar_texto("+591700", "hola", "k", "ref")
    assert r["status"] == "dry_run"


# --------------------------------------------------------------- carga a mano, análisis y vistas


def test_reporte_manual_analisis_y_semana(cliente, dueno, monkeypatch):
    fernando = crear_empleado(cliente, dueno)
    base = f"/api/personal/empleados/{fernando['id']}/reportes"
    lunes = "Hoy revoque. Mañana: 1) revoque muro norte 2) comprar cemento 3) llamar al plomero"
    assert cliente.post(base, json={"fecha": "2026-12-14", "texto": lunes}, headers=dueno).status_code == 201
    assert cliente.post(base, json={"fecha": "2026-12-15", "texto": "Revoque listo."}, headers=dueno).status_code == 201
    assert (
        cliente.post(base, json={"fecha": "2026-12-15", "texto": "Cemento a medias."}, headers=dueno).status_code == 201
    )
    assert cliente.post(base, json={"fecha": "2026-12-17", "texto": "x"}, headers=dueno).status_code == 422
    assert cliente.post(base, json={"fecha": "2026-12-15", "texto": ""}, headers=dueno).status_code == 422

    # Con el análisis apagado no se llama a Claude.
    assert cliente.post("/api/personal/analizar?fecha=2026-12-15", headers=dueno).status_code == 409

    falso = ClaudeFalso(ANALISIS)
    monkeypatch.setattr(config, "ANALISIS_ACTIVO", True)
    monkeypatch.setattr(modulo_analisis.anthropic, "Anthropic", lambda: falso)
    cliente.put("/api/personal/pautas", json={"texto": "Pauta de prueba"}, headers=dueno)
    r = cliente.post("/api/personal/analizar?fecha=2026-12-15", headers=dueno)
    assert r.status_code == 200 and r.json() == [{"empleado": "Fernando", "estado": "analizado", "error": None}]

    llamada = falso.llamadas[0]
    assert llamada["model"] == "claude-opus-5-5"
    assert llamada["fallbacks"] == "default" and llamada["betas"] == ["server-side-fallback-2026-07-01"]
    assert llamada["output_config"]["format"]["type"] == "json_schema"
    assert "Pauta de prueba" in llamada["system"]
    contenido = llamada["messages"][0]["content"]
    assert "llamar al plomero" in contenido  # el plan de ayer es el reporte del lunes
    assert "Revoque listo.\nCemento a medias." in contenido  # los dos mensajes del martes

    dia = cliente.get("/api/personal/dia?fecha=2026-12-15", headers=dueno).json()["empleados"][0]["dia"]
    assert dia["cumplimiento_pct"] == 50 and dia["problemas_sin_avisar"] == 1
    assert dia["analisis"]["plan_manana"] == ["terminar revoque", "comprar cemento"]

    # Volver a analizar reemplaza el análisis, no lo duplica.
    cliente.post("/api/personal/analizar?fecha=2026-12-15", headers=dueno)
    assert len(falso.llamadas) == 2

    # El pedido de hoy recuerda el plan que salió del análisis de ayer.
    enviados = []
    monkeypatch.setattr(
        modulo_bird.Bird, "_post", lambda self, ruta, cuerpo, clave: enviados.append(cuerpo) or {"id": "w"}
    )
    cliente.post("/api/personal/pedir", headers=dueno)
    assert enviados[0]["template"]["parameters"]["plan"] == "1) terminar revoque; 2) comprar cemento"

    semana = cliente.get("/api/personal/semana?desde=2026-12-16", headers=dueno).json()
    assert (semana["desde"], semana["hasta"]) == ("2026-12-14", "2026-12-19")
    fila = semana["empleados"][0]
    assert fila["cumplimiento_pct"] == 50 and semana["cumplimiento_equipo"] == 50
    assert (fila["dias_reportados"], fila["dias_habiles"]) == (2, 3)  # lunes a miércoles
    assert [d["respondio"] for d in fila["dias"]] == [True, True, False, False, False, False]

    detalle = cliente.get(f"/api/personal/empleados/{fernando['id']}?desde=2026-12-14", headers=dueno).json()
    assert len(detalle["dias"]) == 6 and detalle["dias"][1]["cumplimiento_pct"] == 50
    assert detalle["analisis_activo"] is True

    # Borrar al empleado borra sus reportes.
    assert cliente.delete(f"/api/personal/empleados/{fernando['id']}", headers=dueno).status_code == 204
    assert cliente.get("/api/personal/semana", headers=dueno).json()["empleados"] == []


def test_un_error_de_claude_no_frena_al_resto(cliente, dueno, monkeypatch):
    for nombre, tel in (("Ana", "+59170000021"), ("Beto", "+59170000022")):
        emp = crear_empleado(cliente, dueno, nombre, tel)
        cliente.post(
            f"/api/personal/empleados/{emp['id']}/reportes", json={"fecha": "2026-12-16", "texto": "ok"}, headers=dueno
        )

    class Rechaza(ClaudeFalso):
        def create(self, **kw):
            if "Ana" in kw["messages"][0]["content"]:
                return SimpleNamespace(stop_reason="refusal", content=[])
            return super().create(**kw)

    monkeypatch.setattr(config, "ANALISIS_ACTIVO", True)
    monkeypatch.setattr(modulo_analisis.anthropic, "Anthropic", lambda: Rechaza(ANALISIS))
    estados = {x["empleado"]: x["estado"] for x in cliente.post("/api/personal/analizar", headers=dueno).json()}
    assert estados == {"Ana": "error", "Beto": "analizado"}


def test_programador_horarios():
    p = programador.crear()
    trabajos = {t.id: t.trigger for t in p.get_jobs()}
    assert set(trabajos) == {"pedir", "analizar"}
    campos = {t: {f.name: str(f) for f in trigger.fields} for t, trigger in trabajos.items()}
    assert (campos["pedir"]["hour"], campos["pedir"]["minute"]) == ("16", "0")
    assert (campos["analizar"]["hour"], campos["analizar"]["minute"]) == ("17", "10")
    assert campos["pedir"]["day_of_week"] == "mon-sat"
