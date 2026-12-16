"""Lista de insumos con precios y su uso al registrar y corregir gastos."""

from tests.conftest import cabecera
from tests.test_api import crear_encargado, crear_obra, crear_partida


def crear_insumo(cliente, dueno, **extra):
    datos = {"nombre": "Cemento IP-30", "unidad": "bolsa", "precio": 55, "tipo": "material"}
    datos.update(extra)
    r = cliente.post("/api/insumos", json=datos, headers=dueno)
    assert r.status_code == 201, r.text
    return r.json()


def test_crear_listar_editar_y_quitar(cliente, dueno):
    cemento = crear_insumo(cliente, dueno)
    crear_insumo(cliente, dueno, nombre="Arena fina", unidad="m³", precio=120)
    nombres = [i["nombre"] for i in cliente.get("/api/insumos", headers=dueno).json()]
    assert nombres == ["Arena fina", "Cemento IP-30"]

    # El mismo nombre (sin importar mayúsculas ni espacios) no se repite.
    r = cliente.post("/api/insumos", json={"nombre": "  cemento   ip-30", "precio": 60}, headers=dueno)
    assert r.status_code == 409

    r = cliente.put(f"/api/insumos/{cemento['id']}", json={**cemento, "precio": 58}, headers=dueno)
    assert r.status_code == 200 and r.json()["precio"] == 58

    assert cliente.delete(f"/api/insumos/{cemento['id']}", headers=dueno).status_code == 204
    assert [i["nombre"] for i in cliente.get("/api/insumos", headers=dueno).json()] == ["Arena fina"]
    # Se puede volver a crear y reaparece el mismo.
    otra_vez = crear_insumo(cliente, dueno, precio=59)
    assert otra_vez["id"] == cemento["id"] and otra_vez["precio"] == 59


def test_cargar_varios_crea_y_actualiza(cliente, dueno):
    crear_insumo(cliente, dueno)
    r = cliente.post(
        "/api/insumos/varios",
        json={
            "insumos": [
                {"nombre": "Cemento IP-30", "unidad": "bolsa", "precio": 57},
                {"nombre": "Ladrillo 6 huecos", "unidad": "pza", "precio": 1.2},
                {"nombre": "Albañil", "unidad": "día", "precio": 180, "tipo": "mano_obra"},
            ]
        },
        headers=dueno,
    )
    assert r.status_code == 200, r.text
    assert r.json() == {"nuevos": 2, "actualizados": 1}
    precios = {i["nombre"]: i["precio"] for i in cliente.get("/api/insumos", headers=dueno).json()}
    assert precios == {"Albañil": 180, "Cemento IP-30": 57, "Ladrillo 6 huecos": 1.2}


def test_encargado_ve_la_lista_pero_no_la_cambia(cliente, dueno):
    crear_insumo(cliente, dueno)
    obra = crear_obra(cliente, dueno)
    encargado = crear_encargado(cliente, dueno, [obra["id"]])
    assert len(cliente.get("/api/insumos", headers=encargado).json()) == 1
    assert cliente.post("/api/insumos", json={"nombre": "X", "precio": 1}, headers=encargado).status_code == 403


def test_cada_dueno_ve_solo_su_lista(cliente, dueno):
    cemento = crear_insumo(cliente, dueno)
    r = cliente.post("/api/sesion/registro", json={"nombre": "Otro", "correo": "otro@obra.bo", "clave": "clave-segura"})
    otro = cabecera(r.json()["token"])
    assert cliente.get("/api/insumos", headers=otro).json() == []
    assert cliente.put(f"/api/insumos/{cemento['id']}", json=cemento, headers=otro).status_code == 404
    # Tampoco puede usar un insumo ajeno en sus gastos.
    obra = crear_obra(cliente, otro)
    r = cliente.post(
        f"/api/obras/{obra['id']}/gastos",
        json={"tipo": "material", "insumo_id": cemento["id"], "cantidad": 1, "precio_unitario": 55},
        headers=otro,
    )
    assert r.status_code == 404


def test_gasto_desde_insumo_calcula_el_monto_y_actualiza_precio(cliente, dueno):
    cemento = crear_insumo(cliente, dueno)
    obra = crear_obra(cliente, dueno)
    encargado = crear_encargado(cliente, dueno, [obra["id"]])
    r = cliente.post(
        f"/api/obras/{obra['id']}/gastos",
        json={
            "tipo": "material",
            "insumo_id": cemento["id"],
            "cantidad": 10,
            "precio_unitario": 56.5,
            "actualizar_precio": True,
        },
        headers=encargado,
    )
    assert r.status_code == 201, r.text
    gasto = r.json()
    assert gasto["monto"] == 565 and gasto["cantidad"] == 10 and gasto["precio_unitario"] == 56.5
    assert gasto["insumo_nombre"] == "Cemento IP-30" and gasto["insumo_unidad"] == "bolsa"
    assert cliente.get("/api/insumos", headers=dueno).json()[0]["precio"] == 56.5

    # Cantidad sin precio no sirve.
    r = cliente.post(f"/api/obras/{obra['id']}/gastos", json={"tipo": "material", "cantidad": 3}, headers=encargado)
    assert r.status_code == 422


def test_corregir_gasto(cliente, dueno):
    obra = crear_obra(cliente, dueno)
    muro = crear_partida(cliente, dueno, obra["id"])
    encargado = crear_encargado(cliente, dueno, [obra["id"]])
    gasto = cliente.post(
        f"/api/obras/{obra['id']}/gastos", json={"monto": 100, "tipo": "material"}, headers=encargado
    ).json()

    # El encargado corrige su propio gasto: monto, trabajo y descripción.
    r = cliente.put(
        f"/api/gastos/{gasto['id']}",
        json={"monto": 150, "tipo": "material", "partida_id": muro["id"], "descripcion": "Clavos"},
        headers=encargado,
    )
    assert r.status_code == 200, r.text
    corregido = r.json()
    assert corregido["monto"] == 150 and corregido["partida_id"] == muro["id"] and corregido["editado_en"]
    assert cliente.get(f"/api/obras/{obra['id']}/dia", headers=dueno).json()["total_dia"] == 150

    # No puede corregir uno que registró el dueño.
    del_dueno = cliente.post(
        f"/api/obras/{obra['id']}/gastos", json={"monto": 10, "tipo": "transporte"}, headers=dueno
    ).json()
    assert (
        cliente.put(
            f"/api/gastos/{del_dueno['id']}", json={"monto": 1, "tipo": "transporte"}, headers=encargado
        ).status_code
        == 403
    )
    # El dueño sí corrige cualquiera.
    assert (
        cliente.put(f"/api/gastos/{gasto['id']}", json={"monto": 120, "tipo": "material"}, headers=dueno).status_code
        == 200
    )

    # Con el día cerrado ya no se corrige.
    cliente.post(f"/api/obras/{obra['id']}/cierres", json={}, headers=encargado)
    r = cliente.put(f"/api/gastos/{gasto['id']}", json={"monto": 130, "tipo": "material"}, headers=dueno)
    assert r.status_code == 409


def test_no_corrige_gastos_anulados(cliente, dueno):
    obra = crear_obra(cliente, dueno)
    gasto = cliente.post(
        f"/api/obras/{obra['id']}/gastos", json={"monto": 100, "tipo": "material"}, headers=dueno
    ).json()
    cliente.post(f"/api/gastos/{gasto['id']}/anular", json={"motivo": "Repetido"}, headers=dueno)
    r = cliente.put(f"/api/gastos/{gasto['id']}", json={"monto": 1, "tipo": "material"}, headers=dueno)
    assert r.status_code == 409
