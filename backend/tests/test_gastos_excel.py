"""Gastos desde Excel: plantilla, vista previa, errores, guardado sin duplicar y exportación."""

import base64
from datetime import date, datetime, timedelta
from io import BytesIO

from openpyxl import load_workbook

from app import servicios
from tests.test_api import crear_encargado, crear_obra, crear_partida


def _plantilla(cliente, dueno, obra_id):
    r = cliente.get(f"/api/obras/{obra_id}/gastos/plantilla.xlsx", headers=dueno)
    assert r.status_code == 200, r.text
    return load_workbook(BytesIO(r.content))


def _archivo(libro) -> str:
    salida = BytesIO()
    libro.save(salida)
    return base64.b64encode(salida.getvalue()).decode()


def _subir(cliente, dueno, obra_id, archivo, confirmar=False):
    return cliente.post(
        f"/api/obras/{obra_id}/gastos/importar",
        json={"archivo_base64": archivo, "confirmar": confirmar},
        headers=dueno,
    )


def test_plantilla_trae_los_trabajos_de_la_obra(cliente, dueno):
    obra = crear_obra(cliente, dueno)
    crear_partida(cliente, dueno, obra["id"])
    libro = _plantilla(cliente, dueno, obra["id"])
    assert libro.sheetnames[0] == "Gastos"
    titulos = [c.value for c in libro["Gastos"][1]]
    assert titulos[:5] == ["Fecha", "Trabajo (partida)", "Tipo", "Descripción", "Cantidad"]
    trabajos = [c.value for c in libro["Listas"]["A"] if c.value]
    assert set(trabajos) == {"Gastos generales", "Muro 2do piso"}
    assert libro["Gastos"]["H2"].value.startswith("=IF(")


def test_importar_vista_previa_y_guardar_sin_duplicar(cliente, dueno):
    obra = crear_obra(cliente, dueno)
    muro = crear_partida(cliente, dueno, obra["id"])
    libro = _plantilla(cliente, dueno, obra["id"])
    hoja = libro["Gastos"]
    ayer = servicios.hoy() - timedelta(days=1)
    hoja.append([datetime(ayer.year, ayer.month, ayer.day), "muro 2DO piso", "Material", "Cemento", 20, "bolsa", 62.5])
    hoja.append([ayer.strftime("%d/%m/%Y"), None, "mano de obra", "Jornales", "3", "jornal", "180,00", None, "Sí"])
    archivo = _archivo(libro)

    previa = _subir(cliente, dueno, obra["id"], archivo).json()
    assert previa["nuevas"] == 2 and previa["con_errores"] == 0 and previa["guardadas"] == 0
    assert previa["total"] == 1250 + 540
    f1, f2 = previa["filas"]
    assert f1["partida_nombre"] == "Muro 2do piso" and f1["tipo"] == "material" and f1["monto"] == 1250
    assert f2["partida_nombre"] == servicios.NOMBRE_GENERALES and f2["tipo"] == "mano_obra" and f2["con_factura"]
    # La vista previa no guarda nada.
    assert cliente.get(f"/api/obras/{obra['id']}/gastos", headers=dueno).json() == []

    r = _subir(cliente, dueno, obra["id"], archivo, confirmar=True)
    assert r.status_code == 200 and r.json()["guardadas"] == 2
    gastos = cliente.get(f"/api/obras/{obra['id']}/gastos", headers=dueno).json()
    assert len(gastos) == 2
    cemento = next(g for g in gastos if g["descripcion"] == "Cemento")
    assert cemento["partida_id"] == muro["id"] and cemento["cantidad"] == 20 and cemento["precio_unitario"] == 62.5

    # El mismo archivo otra vez: nada nuevo.
    otra = _subir(cliente, dueno, obra["id"], archivo, confirmar=True).json()
    assert otra["ya_importadas"] == 2 and otra["nuevas"] == 0 and otra["guardadas"] == 0
    assert len(cliente.get(f"/api/obras/{obra['id']}/gastos", headers=dueno).json()) == 2


def test_importar_con_errores_no_guarda(cliente, dueno):
    obra = crear_obra(cliente, dueno)
    libro = _plantilla(cliente, dueno, obra["id"])
    hoja = libro["Gastos"]
    manana = servicios.hoy() + timedelta(days=1)
    hoja.append([manana, "No existe", "Comida", "", 0, "", "abc"])
    hoja.append([date(2026, 1, 1), None, "Transporte", "Flete", 1, "viaje", 150])
    archivo = _archivo(libro)

    previa = _subir(cliente, dueno, obra["id"], archivo).json()
    assert previa["con_errores"] == 1
    errores = " ".join(previa["filas"][0]["errores"])
    for texto in ("futura", "No existe", "Tipo", "cantidad", "precio"):
        assert texto in errores, errores
    assert previa["filas"][1]["errores"] == []

    r = _subir(cliente, dueno, obra["id"], archivo, confirmar=True)
    assert r.status_code == 422
    assert cliente.get(f"/api/obras/{obra['id']}/gastos", headers=dueno).json() == []


def test_importar_archivo_malo_y_permisos(cliente, dueno):
    obra = crear_obra(cliente, dueno)
    malo = base64.b64encode(b"esto no es excel").decode()
    assert _subir(cliente, dueno, obra["id"], malo).status_code == 422
    vacio = _archivo(_plantilla(cliente, dueno, obra["id"]))
    assert _subir(cliente, dueno, obra["id"], vacio).status_code == 422
    encargado = crear_encargado(cliente, dueno, [obra["id"]])
    assert _subir(cliente, encargado, obra["id"], vacio).status_code == 403
    assert cliente.get(f"/api/obras/{obra['id']}/gastos/plantilla.xlsx", headers=encargado).status_code == 403


def test_exportar_se_puede_volver_a_leer(cliente, dueno):
    obra = crear_obra(cliente, dueno)
    cliente.post(
        f"/api/obras/{obra['id']}/gastos",
        json={"cantidad": 4, "unidad": "m³", "precio_unitario": 120, "tipo": "material", "descripcion": "Arena"},
        headers=dueno,
    )
    r = cliente.get(f"/api/obras/{obra['id']}/gastos.xlsx", headers=dueno)
    assert r.status_code == 200
    hoja = load_workbook(BytesIO(r.content))["Gastos"]
    fila = [c.value for c in hoja[2]]
    assert fila[1:8] == [servicios.NOMBRE_GENERALES, "Material", "Arena", 4, "m³", 120, 480]
    # Subirlo de nuevo como otra planilla lo reconoce (mismas columnas), sin errores.
    previa = _subir(cliente, dueno, obra["id"], base64.b64encode(r.content).decode()).json()
    assert previa["con_errores"] == 0 and previa["nuevas"] == 1
