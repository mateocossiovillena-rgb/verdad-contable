"""Lista de insumos con precios de cada dueño: la ven el dueño y sus encargados; solo el dueño la cambia."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import obtener_sesion
from app.esquemas import InsumoEntrada, InsumoSalida, InsumosVarios, ResultadoInsumosVarios
from app.modelos import ROL_DUENO, Insumo, Usuario, ahora
from app.seguridad import solo_dueno, usuario_actual

rutas = APIRouter(prefix="/api", tags=["insumos"])


def dueno_de(usuario: Usuario) -> int:
    """Id del dueño cuya lista ve el usuario (el encargado ve la de quien lo invitó)."""
    return usuario.id if usuario.rol == ROL_DUENO else usuario.dueno_id


def insumo_visible(sesion: Session, usuario: Usuario, insumo_id: int) -> Insumo:
    insumo = sesion.get(Insumo, insumo_id)
    if insumo is None or insumo.dueno_id != dueno_de(usuario):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Insumo no encontrado")
    return insumo


def _clave(nombre: str) -> str:
    return " ".join(nombre.split()).casefold()


def _buscar_por_nombre(sesion: Session, dueno_id: int, nombre: str) -> Insumo | None:
    # Las listas son de cientos de filas: comparar en Python evita diferencias de mayúsculas con tildes.
    clave = _clave(nombre)
    for insumo in sesion.scalars(select(Insumo).where(Insumo.dueno_id == dueno_id).order_by(Insumo.activo.desc())):
        if _clave(insumo.nombre) == clave:
            return insumo
    return None


def _aplicar(insumo: Insumo, datos: InsumoEntrada) -> None:
    if insumo.precio is None or insumo.precio != datos.precio:
        insumo.actualizado_en = ahora()
    insumo.nombre = " ".join(datos.nombre.split())
    insumo.unidad = datos.unidad.strip()
    insumo.precio = datos.precio
    insumo.tipo = datos.tipo
    insumo.proveedor = datos.proveedor.strip()
    insumo.activo = True


@rutas.get("/insumos", response_model=list[InsumoSalida])
def listar_insumos(usuario: Usuario = Depends(usuario_actual), sesion: Session = Depends(obtener_sesion)):
    return list(
        sesion.scalars(
            select(Insumo)
            .where(Insumo.dueno_id == dueno_de(usuario), Insumo.activo.is_(True))
            .order_by(func.lower(Insumo.nombre))
        )
    )


@rutas.post("/insumos", response_model=InsumoSalida, status_code=status.HTTP_201_CREATED)
def crear_insumo(datos: InsumoEntrada, dueno: Usuario = Depends(solo_dueno), sesion: Session = Depends(obtener_sesion)):
    existente = _buscar_por_nombre(sesion, dueno.id, datos.nombre)
    if existente is not None and existente.activo:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Ya tienes «{existente.nombre}» en la lista")
    insumo = existente or Insumo(dueno_id=dueno.id)
    _aplicar(insumo, datos)
    sesion.add(insumo)
    sesion.commit()
    return insumo


@rutas.post("/insumos/varios", response_model=ResultadoInsumosVarios)
def cargar_varios(
    datos: InsumosVarios, dueno: Usuario = Depends(solo_dueno), sesion: Session = Depends(obtener_sesion)
):
    nuevos = actualizados = 0
    existentes: dict[str, Insumo] = {}
    for insumo in sesion.scalars(select(Insumo).where(Insumo.dueno_id == dueno.id).order_by(Insumo.activo)):
        existentes[_clave(insumo.nombre)] = insumo  # el activo queda último y gana
    tocados: set[str] = set()
    for entrada in datos.insumos:
        clave = _clave(entrada.nombre)
        insumo = existentes.get(clave)
        if insumo is None:
            insumo = existentes[clave] = Insumo(dueno_id=dueno.id)
            sesion.add(insumo)
            nuevos += 1
            tocados.add(clave)
        elif clave not in tocados:
            actualizados += 1
            tocados.add(clave)
        _aplicar(insumo, entrada)
    sesion.commit()
    return ResultadoInsumosVarios(nuevos=nuevos, actualizados=actualizados)


@rutas.put("/insumos/{insumo_id}", response_model=InsumoSalida)
def editar_insumo(
    insumo_id: int,
    datos: InsumoEntrada,
    dueno: Usuario = Depends(solo_dueno),
    sesion: Session = Depends(obtener_sesion),
):
    insumo = insumo_visible(sesion, dueno, insumo_id)
    otro = _buscar_por_nombre(sesion, dueno.id, datos.nombre)
    if otro is not None and otro.id != insumo.id and otro.activo:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Ya tienes «{otro.nombre}» en la lista")
    _aplicar(insumo, datos)
    sesion.commit()
    return insumo


@rutas.delete("/insumos/{insumo_id}", status_code=status.HTTP_204_NO_CONTENT)
def quitar_insumo(insumo_id: int, dueno: Usuario = Depends(solo_dueno), sesion: Session = Depends(obtener_sesion)):
    insumo = insumo_visible(sesion, dueno, insumo_id)
    insumo.activo = False
    sesion.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
