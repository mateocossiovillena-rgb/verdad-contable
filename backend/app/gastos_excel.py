"""Gastos en Excel: plantilla para llenar, lectura con vista previa y exportación.

La plantilla y la exportación tienen las mismas columnas, así un archivo exportado se puede corregir y volver
a subir. Cada fila de un archivo importado se marca con un id que sale del contenido del archivo y del número de
fila: subir dos veces el mismo archivo no duplica gastos.
"""

from __future__ import annotations

import hashlib
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from app.esquemas import total_gasto
from app.modelos import TIPOS_GASTO, Partida

HOJA = "Gastos"
COLUMNAS = [
    "Fecha",
    "Trabajo (partida)",
    "Tipo",
    "Descripción",
    "Cantidad",
    "Unidad",
    "Precio unitario",
    "Total",
    "Con factura",
]
ANCHOS = (12, 30, 14, 36, 11, 10, 15, 14, 12)
FILAS_PLANTILLA = 300
MAX_FILAS = 2000
FORMATO_DINERO = "#,##0.00"


def _sin_tildes(texto: str) -> str:
    plano = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in plano if not unicodedata.combining(c)).strip().lower()


def _encabezado(hoja, moneda: str) -> None:
    nombres = [f"{c} ({moneda})" if c in ("Precio unitario", "Total") else c for c in COLUMNAS]
    hoja.append(nombres)
    for celda in hoja[1]:
        celda.font = Font(bold=True)
        celda.fill = PatternFill("solid", fgColor="E7E5E4")
    for i, ancho in enumerate(ANCHOS):
        hoja.column_dimensions[chr(ord("A") + i)].width = ancho
    hoja.freeze_panes = "A2"


def _guardar(libro: Workbook) -> BytesIO:
    archivo = BytesIO()
    libro.save(archivo)
    archivo.seek(0)
    return archivo


# --- Plantilla ---


def plantilla(partidas: list[Partida], moneda: str) -> BytesIO:
    libro = Workbook()
    hoja = libro.active
    hoja.title = HOJA
    _encabezado(hoja, moneda)

    listas = libro.create_sheet("Listas")
    nombres = [p.nombre for p in partidas]
    for i, nombre in enumerate(nombres, 1):
        listas.cell(row=i, column=1, value=nombre)
    for i, etiqueta in enumerate(TIPOS_GASTO.values(), 1):
        listas.cell(row=i, column=2, value=etiqueta)
    listas.sheet_state = "hidden"

    ultima = FILAS_PLANTILLA + 1
    if nombres:
        v_partida = DataValidation(type="list", formula1=f"=Listas!$A$1:$A${len(nombres)}", allow_blank=True)
        v_partida.add(f"B2:B{ultima}")
        hoja.add_data_validation(v_partida)
    v_tipo = DataValidation(type="list", formula1=f"=Listas!$B$1:$B${len(TIPOS_GASTO)}", allow_blank=True)
    v_tipo.add(f"C2:C{ultima}")
    v_factura = DataValidation(type="list", formula1='"Sí,No"', allow_blank=True)
    v_factura.add(f"I2:I{ultima}")
    hoja.add_data_validation(v_tipo)
    hoja.add_data_validation(v_factura)
    for fila in range(2, ultima + 1):
        hoja.cell(row=fila, column=1).number_format = "DD/MM/YYYY"
        hoja.cell(row=fila, column=7).number_format = FORMATO_DINERO
        total = hoja.cell(row=fila, column=8, value=f'=IF(AND(E{fila}<>"",G{fila}<>""),E{fila}*G{fila},"")')
        total.number_format = FORMATO_DINERO

    ayuda = libro.create_sheet("Cómo llenar")
    for linea in (
        "Una fila por gasto. El total se calcula solo: cantidad × precio unitario.",
        "Fecha: día del gasto (dd/mm/aaaa). No se aceptan fechas futuras.",
        "Trabajo: elige de la lista. Si lo dejas vacío, va a Gastos generales.",
        "Tipo: Material, Mano de obra, Contratista, Gastos menores o Transporte.",
        "Cantidad y precio unitario: obligatorios y mayores a cero. Unidad: bolsa, m³, día, viaje…",
        "Con factura: Sí o No (vacío = No).",
        "Al subir el archivo verás una vista previa; nada se guarda hasta que confirmes.",
        "Si subes el mismo archivo otra vez, las filas que ya entraron no se duplican.",
    ):
        ayuda.append([linea])
    ayuda.column_dimensions["A"].width = 100
    return _guardar(libro)


# --- Exportación ---


def exportar(gastos: list[dict], moneda: str) -> BytesIO:
    libro = Workbook()
    hoja = libro.active
    hoja.title = HOJA
    _encabezado(hoja, moneda)
    hoja.cell(row=1, column=len(COLUMNAS) + 1, value="Registró").font = Font(bold=True)
    hoja.column_dimensions[chr(ord("A") + len(COLUMNAS))].width = 20
    for g in gastos:
        cantidad = g.get("cantidad")
        precio = g.get("precio_unitario")
        hoja.append(
            [
                g["fecha"],
                g["partida_nombre"],
                TIPOS_GASTO.get(g["tipo"], g["tipo"]),
                g["descripcion"],
                float(cantidad) if cantidad is not None else None,
                g.get("unidad") or "",
                float(precio) if precio is not None else None,
                float(g["monto"]),
                "Sí" if g["con_factura"] else "No",
                g["usuario_nombre"],
            ]
        )
        fila = hoja.max_row
        hoja.cell(row=fila, column=1).number_format = "DD/MM/YYYY"
        hoja.cell(row=fila, column=7).number_format = FORMATO_DINERO
        hoja.cell(row=fila, column=8).number_format = FORMATO_DINERO
    fila_total = hoja.max_row + 1
    hoja.cell(row=fila_total, column=7, value="TOTAL").font = Font(bold=True)
    if gastos:
        celda = hoja.cell(row=fila_total, column=8, value=f"=SUM(H2:H{fila_total - 1})")
        celda.number_format = FORMATO_DINERO
        celda.font = Font(bold=True)
    return _guardar(libro)


# --- Lectura ---


@dataclass
class FilaLeida:
    fila: int
    id_cliente: str
    fecha: date | None = None
    partida: Partida | None = None
    partida_nombre: str = ""
    tipo: str = ""
    descripcion: str = ""
    cantidad: Decimal | None = None
    unidad: str = ""
    precio_unitario: Decimal | None = None
    monto: Decimal | None = None
    con_factura: bool = False
    errores: list[str] = field(default_factory=list)
    ya_importada: bool = False


class ArchivoInvalido(ValueError):
    pass


def _fecha(valor) -> date | None:
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    if isinstance(valor, str):
        texto = valor.strip()
        for formato in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%y"):
            try:
                return datetime.strptime(texto, formato).date()
            except ValueError:
                continue
    raise ValueError


def _numero(valor) -> Decimal:
    if isinstance(valor, bool):
        raise ValueError
    if isinstance(valor, int | float):
        return Decimal(str(valor))
    if isinstance(valor, str):
        texto = valor.strip().replace(" ", "")
        # Admite 1.234,50 y 1234.50
        if "," in texto:
            texto = texto.replace(".", "").replace(",", ".")
        try:
            return Decimal(texto)
        except InvalidOperation:
            raise ValueError from None
    raise ValueError


def _texto(valor) -> str:
    if valor is None:
        return ""
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    return str(valor).strip()


def leer(contenido: bytes, partidas: list[Partida], generales: Partida, hoy: date) -> list[FilaLeida]:
    """Lee la hoja de gastos y valida cada fila. No toca la base de datos."""
    try:
        libro = load_workbook(BytesIO(contenido), read_only=True, data_only=True)
    except Exception:
        raise ArchivoInvalido("El archivo no es un Excel (.xlsx) válido") from None
    hoja = libro[HOJA] if HOJA in libro.sheetnames else libro.worksheets[0]

    huella = hashlib.sha256(contenido).hexdigest()[:40]
    por_nombre = {_sin_tildes(p.nombre): p for p in partidas}
    tipos = {_sin_tildes(etiqueta): clave for clave, etiqueta in TIPOS_GASTO.items()}
    tipos.update({clave: clave for clave in TIPOS_GASTO})
    # Nombres anteriores, para planillas bajadas antes del cambio.
    tipos.update({"subcontrato": "subcontrato", "caja chica": "caja_chica"})

    filas: list[FilaLeida] = []
    for numero, celdas in enumerate(hoja.iter_rows(min_row=2, max_col=len(COLUMNAS), values_only=True), 2):
        celdas = list(celdas) + [None] * (len(COLUMNAS) - len(celdas))
        f_fecha, f_partida, f_tipo, f_desc, f_cant, f_unidad, f_precio, _total, f_factura = celdas
        if all(_texto(c) == "" for c in (f_fecha, f_partida, f_tipo, f_desc, f_cant, f_unidad, f_precio)):
            continue
        if _sin_tildes(_texto(f_precio)) == "total" and _texto(f_fecha) == "":
            continue  # fila de totales de un archivo exportado
        if len(filas) >= MAX_FILAS:
            raise ArchivoInvalido(f"El archivo tiene más de {MAX_FILAS} gastos; divídelo en partes")
        fila = FilaLeida(fila=numero, id_cliente=f"xlsx-{huella}-{numero}")
        filas.append(fila)

        try:
            fila.fecha = _fecha(f_fecha)
            if fila.fecha > hoy:
                fila.errores.append("La fecha es futura")
        except ValueError:
            fila.errores.append("Fecha vacía o no válida (usa dd/mm/aaaa)")

        nombre = _texto(f_partida)
        if not nombre:
            fila.partida = generales
        else:
            fila.partida = por_nombre.get(_sin_tildes(nombre))
            if fila.partida is None:
                fila.errores.append(f"No hay un trabajo llamado «{nombre}» en esta obra")
        fila.partida_nombre = fila.partida.nombre if fila.partida else nombre

        tipo = _texto(f_tipo)
        fila.tipo = tipos.get(_sin_tildes(tipo).replace(" ", "_"), "") or tipos.get(_sin_tildes(tipo), "")
        if not fila.tipo:
            fila.errores.append("Tipo vacío o no válido" if tipo else "Falta el tipo")

        fila.descripcion = _texto(f_desc)[:2000]
        fila.unidad = _texto(f_unidad)[:20]

        try:
            fila.cantidad = _numero(f_cant)
            if fila.cantidad <= 0:
                fila.errores.append("La cantidad debe ser mayor a cero")
        except ValueError:
            fila.cantidad = None
            fila.errores.append("Falta la cantidad o no es un número")
        try:
            fila.precio_unitario = _numero(f_precio).quantize(Decimal("0.01"))
            if fila.precio_unitario <= 0:
                fila.errores.append("El precio unitario debe ser mayor a cero")
        except (ValueError, InvalidOperation):
            fila.precio_unitario = None
            fila.errores.append("Falta el precio unitario o no es un número")
        if fila.cantidad is not None and fila.precio_unitario is not None and fila.cantidad > 0:
            fila.cantidad = fila.cantidad.quantize(Decimal("0.001"))
            fila.monto = total_gasto(fila.cantidad, fila.precio_unitario)
            if fila.monto >= Decimal("1e12"):
                fila.errores.append("El total es demasiado grande")

        fila.con_factura = _sin_tildes(_texto(f_factura)) in ("si", "s", "x", "1", "true")
    libro.close()
    return filas
