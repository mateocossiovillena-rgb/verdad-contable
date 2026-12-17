"""Carga una obra de ejemplo para probar la app.

Uso:  python -m app.datos_demo
Crea (si no existen) estos usuarios:
  dueño     demo@verdadcontable.bo / demo1234
  encargado 70000000 / PIN 123456
"""

import random
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select

from app import config, servicios
from app.db import FabricaSesion
from app.esquemas import total_gasto
from app.modelos import (
    ROL_DUENO,
    ROL_ENCARGADO,
    Actividad,
    Asignacion,
    Avance,
    Dependencia,
    Fase,
    Gasto,
    Obra,
    Partida,
    Usuario,
)
from app.seguridad import cifrar_clave

CORREO_DEMO = "demo@verdadcontable.bo"

# Unidad y precio unitario de los gastos de ejemplo; None = global (cantidad 1 y el precio es el total).
PRECIOS_DEMO: dict[str, tuple[str, int | None]] = {
    "material": ("bolsa", 62),
    "mano_obra": ("jornal", 180),
    "subcontrato": ("global", None),
    "caja_chica": ("global", None),
    "transporte": ("viaje", 150),
}

# (código, nombre, fase, día de inicio, duración en días, presupuesto Bs, ritmo de avance, ritmo de gasto)
# Ritmo 1.0 = va según lo previsto; menor = atrasado; mayor gasto = gasta de más.
PARTIDAS = [
    ("1", "Excavación y cimientos", "Obra gruesa", 0, 14, 28000, 1.00, 0.95),
    ("2", "Columnas y vigas 1er piso", "Obra gruesa", 10, 20, 46000, 0.95, 1.10),
    ("3", "Muros de ladrillo 1er piso", "Obra gruesa", 20, 25, 38000, 0.80, 1.05),
    ("4", "Losa 2do piso", "Obra gruesa", 40, 15, 52000, 0.60, 1.25),
    ("5", "Muros 2do piso", "Obra gruesa", 55, 20, 34000, 1.00, 1.00),
    ("6", "Instalación eléctrica", "Instalaciones", 60, 25, 18000, 1.00, 1.00),
    ("7", "Instalación sanitaria", "Instalaciones", 60, 25, 16000, 1.00, 1.00),
    ("8", "Revoques y pisos", "Acabados", 80, 25, 30000, 1.00, 1.00),
]
# Cronograma con las mismas fechas que las partidas: (predecesora, sucesora, días de espera entre ambas).
# Con estos enlaces la ruta crítica es columnas → losa → muros 2do piso → revoques.
DEPENDENCIAS = [("2", "4", 10), ("4", "5", 0), ("4", "6", 5), ("4", "7", 5), ("5", "8", 5)]
DIAS_TRANSCURRIDOS = 48
TIPOS = ["material", "material", "material", "mano_obra", "mano_obra", "transporte", "subcontrato"]
DESCRIPCIONES = {
    "material": ["Cemento", "Fierro de 3/8", "Ladrillo 6 huecos", "Arena y grava", "Clavos y alambre"],
    "mano_obra": ["Jornales albañiles", "Pago ayudantes semana", "Jornal maestro"],
    "transporte": ["Flete volqueta", "Taxi carga materiales"],
    "subcontrato": ["Encofrado (subcontrato)", "Fierrero a destajo"],
}


def cargar() -> None:
    aleatorio = random.Random(7)
    hoy = servicios.hoy()
    inicio = hoy - timedelta(days=DIAS_TRANSCURRIDOS)
    with FabricaSesion() as sesion:
        if sesion.scalar(select(Usuario).where(Usuario.correo == CORREO_DEMO)):
            print("Los datos de demostración ya existen.")
            return
        dueno = Usuario(
            nombre="Constructora Demo", correo=CORREO_DEMO, rol=ROL_DUENO, clave_hash=cifrar_clave("demo1234")
        )
        sesion.add(dueno)
        sesion.flush()
        encargado = Usuario(
            nombre="Don Pedro (encargado)",
            telefono="70000000",
            rol=ROL_ENCARGADO,
            clave_hash=cifrar_clave("123456"),
            dueno_id=dueno.id,
        )
        sesion.add(encargado)
        obra = Obra(
            dueno_id=dueno.id,
            nombre="Casa familia Quispe",
            ubicacion="Zona Sur, La Paz",
            cliente="Juan Quispe",
            fecha_inicio=inicio,
            fecha_fin=inicio + timedelta(days=105),
        )
        sesion.add(obra)
        sesion.flush()
        sesion.add(Asignacion(usuario_id=encargado.id, obra_id=obra.id))
        generales = servicios.partida_generales(sesion, obra)
        partidas: dict[str, Partida] = {}

        for orden, (codigo, nombre, fase, desde, dias, presupuesto, ritmo_avance, ritmo_gasto) in enumerate(
            PARTIDAS, 1
        ):
            p_inicio = inicio + timedelta(days=desde)
            p_fin = p_inicio + timedelta(days=dias - 1)
            partida = Partida(
                obra_id=obra.id,
                codigo=codigo,
                nombre=nombre,
                fase=fase,
                fecha_inicio=p_inicio,
                fecha_fin=p_fin,
                presupuesto=Decimal(presupuesto),
                orden=orden,
            )
            sesion.add(partida)
            sesion.flush()
            partidas[codigo] = partida
            dia = p_inicio
            while dia <= min(p_fin, hoy - timedelta(days=1)):
                fraccion_plan = ((dia - p_inicio).days + 1) / dias
                # Avance cada 3 días.
                if (dia - p_inicio).days % 3 == 2 or dia == p_fin:
                    pct = min(100, round(fraccion_plan * 100 * ritmo_avance / 5) * 5)
                    sesion.add(
                        Avance(partida_id=partida.id, fecha=dia, porcentaje=Decimal(pct), usuario_id=encargado.id)
                    )
                # Uno o dos gastos por día.
                gasto_dia = presupuesto / dias * ritmo_gasto
                for _ in range(aleatorio.choice([1, 1, 2])):
                    tipo = aleatorio.choice(TIPOS)
                    unidad, precio = PRECIOS_DEMO[tipo]
                    if precio is None:
                        cantidad, precio = Decimal("1"), Decimal(str(round(gasto_dia * aleatorio.uniform(0.4, 0.9))))
                    else:
                        cantidad = Decimal(max(1, round(gasto_dia * aleatorio.uniform(0.4, 0.9) / precio)))
                        precio = Decimal(precio)
                    sesion.add(
                        Gasto(
                            obra_id=obra.id,
                            partida_id=partida.id,
                            fecha=dia,
                            monto=total_gasto(cantidad, precio),
                            cantidad=cantidad,
                            unidad=unidad,
                            precio_unitario=precio,
                            tipo=tipo,
                            descripcion=aleatorio.choice(DESCRIPCIONES[tipo]),
                            con_factura=aleatorio.random() < 0.45,
                            usuario_id=encargado.id,
                        )
                    )
                dia += timedelta(days=1)

        _cargar_cronograma(sesion, obra, inicio, partidas)

        for d in range(DIAS_TRANSCURRIDOS):
            fecha = inicio + timedelta(days=d)
            if d % 5 == 0:
                sesion.add(
                    Gasto(
                        obra_id=obra.id,
                        partida_id=generales.id,
                        fecha=fecha,
                        monto=Decimal(precio_caja := aleatorio.choice([35, 50, 80, 120])),
                        cantidad=Decimal("1"),
                        unidad="global",
                        precio_unitario=Decimal(precio_caja),
                        tipo="caja_chica",
                        descripcion="Refrigerio y agua",
                        con_factura=False,
                        usuario_id=encargado.id,
                    )
                )
        sesion.flush()
        sesion.commit()
        print("Listo. Dueño: demo@verdadcontable.bo / demo1234 · Encargado: 70000000 / PIN 123456")


def _cargar_cronograma(sesion, obra: Obra, inicio, partidas: dict[str, Partida]) -> None:
    """Una fase por cada fase de las partidas y una actividad por partida, con sus mismas fechas.

    Cada partida queda unida a su actividad, como si la obra se hubiera armado desde el cronograma.
    """
    fases: dict[str, Fase] = {}
    actividades: dict[str, Actividad] = {}
    sucesoras = {suc for _, suc, _ in DEPENDENCIAS}
    for codigo, nombre, fase, desde, dias, *_ in PARTIDAS:
        if fase not in fases:
            fases[fase] = Fase(obra_id=obra.id, nombre=fase, orden=len(fases) + 1)
            sesion.add(fases[fase])
            sesion.flush()
        p_inicio = inicio + timedelta(days=desde)
        actividades[codigo] = Actividad(
            obra_id=obra.id,
            fase_id=fases[fase].id,
            nombre=nombre,
            duracion_dias=dias,
            # Con predecesoras la fecha sale de ellas; sin predecesoras, de la fecha manual.
            inicio_manual=None if codigo in sucesoras else p_inicio,
            fecha_inicio=p_inicio,
            fecha_fin=p_inicio + timedelta(days=dias - 1),
            orden=len(actividades) + 1,
        )
        sesion.add(actividades[codigo])
    sesion.flush()
    for codigo, partida in partidas.items():
        partida.desde_cronograma = True
        partida.actividad_id = actividades[codigo].id
    for pred, suc, espera in DEPENDENCIAS:
        sesion.add(
            Dependencia(predecesora_id=actividades[pred].id, sucesora_id=actividades[suc].id, desfase_dias=espera)
        )
    servicios.recalcular_cronograma(sesion, obra)
    for codigo, _, _, desde, *_ in PARTIDAS:
        # Si alguien cambia PARTIDAS o DEPENDENCIAS sin cuadrarlos, mejor fallar que mostrar dos calendarios.
        assert actividades[codigo].fecha_inicio == inicio + timedelta(days=desde), codigo


if __name__ == "__main__":
    if config.ENTORNO == "produccion":
        # El usuario demo tiene clave pública (está en este archivo): nunca en el servidor real.
        raise SystemExit("Los datos demo no se cargan con ENTORNO=produccion.")
    cargar()
