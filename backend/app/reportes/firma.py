"""Verificación de firma de los webhooks de Bird (estándar "Standard Webhooks").

Bird manda tres headers:
  webhook-id         identifica la entrega (los reintentos repiten el mismo id)
  webhook-timestamp  segundos Unix del intento
  webhook-signature  "v1,<base64 HMAC-SHA256>", a veces varias separadas por espacio
La firma es HMAC-SHA256 de "{id}.{timestamp}.{cuerpo crudo}" con la clave que sale de
quitarle "whsec_" al secreto y decodificar el resto en base64.
"""

import base64
import hashlib
import hmac
import time
from collections.abc import Mapping

TOLERANCIA_SEGUNDOS = 5 * 60


class FirmaInvalida(Exception):
    pass


def _clave(secreto: str) -> bytes:
    if not secreto.startswith("whsec_"):
        raise FirmaInvalida("El secreto del webhook debe empezar con whsec_")
    return base64.b64decode(secreto[len("whsec_") :])


def firmar(secreto: str, webhook_id: str, timestamp: str, cuerpo: bytes) -> str:
    """Calcula la firma (se usa en las pruebas para simular a Bird)."""
    mensaje = f"{webhook_id}.{timestamp}.".encode() + cuerpo
    digest = hmac.new(_clave(secreto), mensaje, hashlib.sha256).digest()
    return "v1," + base64.b64encode(digest).decode()


def verificar(secreto: str, headers: Mapping[str, str], cuerpo: bytes, ahora: float | None = None) -> str:
    """Devuelve el webhook-id si la firma es válida; si no, lanza FirmaInvalida."""
    h = {k.lower(): v for k, v in headers.items()}
    webhook_id = h.get("webhook-id")
    timestamp = h.get("webhook-timestamp")
    firmas = h.get("webhook-signature")
    if not (webhook_id and timestamp and firmas):
        raise FirmaInvalida("Faltan headers de firma")
    try:
        ts = int(timestamp)
    except ValueError as e:
        raise FirmaInvalida("webhook-timestamp inválido") from e
    ahora = time.time() if ahora is None else ahora
    if abs(ahora - ts) > TOLERANCIA_SEGUNDOS:
        raise FirmaInvalida("Entrega demasiado vieja o del futuro")
    esperada = firmar(secreto, webhook_id, timestamp, cuerpo).split(",", 1)[1]
    for parte in firmas.split(" "):
        version, _, valor = parte.partition(",")
        if version == "v1" and hmac.compare_digest(valor, esperada):
            return webhook_id
    raise FirmaInvalida("Firma no coincide")
