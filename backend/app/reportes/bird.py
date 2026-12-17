"""Cliente mínimo de la API de Bird para WhatsApp.

- POST https://{region}.platform.bird.com/v1/whatsapp/messages
  Autenticación: header "Authorization: Bearer <BIRD_API_KEY>".
  Header "Idempotency-Key" para que un reintento no mande ni cobre dos veces.
  Respuestas: 202 aceptado; 422 datos inválidos o ventana de 24 h cerrada; 402 sin saldo (E07001).
Con DRY_RUN=true no sale nada: solo se anota en el log.
"""

import logging

import httpx

from app import config

log = logging.getLogger("bird")


class BirdError(Exception):
    def __init__(self, status: int, cuerpo: str):
        super().__init__(f"Bird respondió {status}: {cuerpo[:500]}")
        self.status = status
        self.cuerpo = cuerpo


def url_base() -> str:
    # Bird elige la región por el prefijo de la clave: bk_us1_... o bk_eu1_...
    region = "eu1" if config.BIRD_API_KEY.startswith(("bk_eu1_", "bm_eu1_")) else "us1"
    return f"https://{region}.platform.bird.com"


class Bird:
    def __init__(self, cliente_http: httpx.Client | None = None):
        self.http = cliente_http

    def _post(self, ruta: str, cuerpo: dict, idempotency_key: str) -> dict:
        if config.DRY_RUN:
            log.info("[DRY_RUN] POST %s key=%s cuerpo=%s", ruta, idempotency_key, cuerpo)
            return {"id": f"dry_{idempotency_key}", "status": "dry_run"}
        http = self.http or httpx.Client(timeout=30)
        r = http.post(
            f"{url_base()}{ruta}",
            json=cuerpo,
            headers={
                "Authorization": f"Bearer {config.BIRD_API_KEY}",
                "Content-Type": "application/json",
                "Idempotency-Key": idempotency_key,
            },
        )
        if r.status_code >= 300:
            raise BirdError(r.status_code, r.text)
        return r.json()

    def enviar_plantilla(self, para: str, parametros: dict, idempotency_key: str, referencia: str) -> dict:
        cuerpo = {
            "to": para,
            "from": config.BIRD_FROM,
            "template": {
                "slug": config.PLANTILLA_SLUG,
                "language": config.PLANTILLA_IDIOMA,
                "parameters": parametros,
            },
            "reference": referencia,
            "tags": [{"name": "flujo", "value": "reporte-diario"}],
        }
        return self._post("/v1/whatsapp/messages", cuerpo, idempotency_key)

    def enviar_texto(self, para: str, texto: str, idempotency_key: str, referencia: str) -> dict:
        """Texto libre: solo llega si la persona escribió al número en las últimas 24 h."""
        cuerpo = {
            "to": para,
            "from": config.BIRD_FROM,
            "text": {"body": texto},
            "reference": referencia,
            "tags": [{"name": "flujo", "value": "reporte-diario"}],
        }
        return self._post("/v1/whatsapp/messages", cuerpo, idempotency_key)
