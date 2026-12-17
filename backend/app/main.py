"""Aplicación FastAPI: API en /api y la app web compilada en /."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import config
from app.rutas import cronograma, insumos, obras, personal, registros, sesion


@asynccontextmanager
async def ciclo_de_vida(_app: FastAPI):
    programador = None
    if config.REPORTES_ACTIVO:
        # Pedido de reportes por WhatsApp y análisis diario (un solo proceso de uvicorn).
        from app.reportes import programador as modulo

        programador = modulo.crear()
        programador.start()
    yield
    if programador is not None:
        programador.shutdown(wait=False)


app = FastAPI(title="Verdad Contable", version="0.1.0", lifespan=ciclo_de_vida)
app.include_router(sesion.rutas)
app.include_router(obras.rutas)
app.include_router(registros.rutas)
app.include_router(cronograma.rutas)
app.include_router(insumos.rutas)
app.include_router(personal.rutas)
app.include_router(personal.webhooks)


@app.get("/api/salud")
def salud():
    return {"estado": "ok"}


if (config.CARPETA_FRONTEND / "index.html").is_file():
    app.mount("/assets", StaticFiles(directory=config.CARPETA_FRONTEND / "assets"), name="assets")

    @app.get("/{ruta:path}", include_in_schema=False)
    def app_web(ruta: str):
        if ruta.startswith(("api/", "webhooks/")):
            raise HTTPException(404, "No encontrado")
        archivo = (config.CARPETA_FRONTEND / ruta).resolve()
        if ruta and archivo.is_file() and config.CARPETA_FRONTEND.resolve() in archivo.parents:
            return FileResponse(archivo)
        # Cualquier otra ruta la resuelve la app de React.
        return FileResponse(config.CARPETA_FRONTEND / "index.html", headers={"Cache-Control": "no-cache"})
