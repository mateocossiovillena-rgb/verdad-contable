# Verdad Contable

App de control de obra para constructores (PyMEs y emprendedores de la construcción en Bolivia).
Responde dos preguntas que hoy nadie responde en obra:

1. **¿Dónde debería estar mi obra según lo que gasté, y voy atrasado?**
2. **Al final del día, entre todo el desorden y la informalidad, ¿cuánto gasté realmente en esta casa?**

Idioma de la interfaz y de la documentación: español. Moneda por defecto: Bs (bolivianos).

## Módulos

### MVP (v1) — app chica a propósito (se achicó el 2026-12-17)
Solo tres cosas:
1. **Planificar**: obra → fases → actividades con duración, predecesoras (ruta crítica, Gantt) y su costo
   previsto (mano de obra y materiales). Cada actividad es una partida: ahí caen gastos y avance.
2. **Registrar**: gastos como **cantidad × precio unitario** (el total sale solo), con tipo, partida, foto y
   factura sí/no; también **desde Excel** (plantilla → vista previa → guardar, sin duplicar si se sube dos
   veces). Avance físico en % por partida. Cola sin señal en el celular.
3. **Curva de avance vs. gasto** (curva S: planificado / ganado / gastado) con índices EVM y semáforo.
No volver a agregar hitos, cierre del día, pantalla de alertas, estimación desde plano ni lo del Kit TCM
(este último vive solo en la rama `kit-tcm`) salvo que el usuario lo pida.

### Versión 2 (no construir todavía)
3. **Súper de insumos / marketplace** (hoy existe la lista de precios propia de cada dueño, `Insumo`): ferreterías y proveedores locales publican y actualizan sus propios
   precios; el presupuesto de las fases pendientes se recalcula con precios vivos.
4. Cotizaciones rápidas de subcontratistas (plomería, carpintería, mampostería) para tener un número externo
   con el cual compararse.

## Cálculos (Valor Ganado / EVM, estándar PMBOK)
- **BAC**: presupuesto total de la partida/obra.
- **PV** (valor planificado): lo que debería haberse ejecutado a una fecha según el cronograma.
- **EV** (valor ganado): BAC × % de avance físico real.
- **AC** (costo real): suma de gastos registrados.
- **SV = EV − PV**, **SPI = EV / PV** → SPI < 1 = atrasado.
- **CV = EV − AC**, **CPI = EV / AC** → CPI < 1 = gastando más de lo que avanza.
- **EAC = BAC / CPI**: estimación de costo final.
- "Dónde debería estar según lo gastado": avance esperado = AC / BAC (comparar con el avance físico real).
Todos los cálculos van en un módulo propio con tests.

## Usuarios
- Dueño/constructor: ve todas sus obras, alertas y totales.
- Maestro de obra / encargado: registra gastos y avance desde el celular, rápido y sin complicaciones.
Debe funcionar bien en celular (mobile first).

## REGLA DE LICENCIAS (obligatoria)
- En `../referencias/OpenConstructionERP` hay un clon de OpenConstructionERP, licencia **AGPL-3.0**.
- Se puede LEER para entender ideas, funciones, flujos y estructura.
- **Nunca** copiar, adaptar, traducir ni parafrasear su código, nombres de archivos internos, esquemas de base
  de datos o textos dentro de este proyecto. Todo el código de Verdad Contable se escribe desde cero.
- No modificar nada dentro de la carpeta de referencias.

## Stack
FastAPI + SQLAlchemy/Alembic + PostgreSQL (SQLite en local) · React + TypeScript + Vite + Tailwind (PWA).
Ver docs/plan-mvp.md. Python 3.12 en local y en producción.

## Estado
- [x] MVP construido y publicado en Render (2026-10-30; hoy suspendido a propósito hasta que la empresa la use).
- [x] 2026-12-17 se achicó: fuera estimación desde plano (DXF/IFC, catálogo), hitos, cierre del día y pantalla
      de Alertas (el semáforo queda en el Resumen y en la tarjeta de cada obra). Gasto = cantidad × precio
      unitario (`Gasto.cantidad`, `unidad`, `precio_unitario`; los gastos viejos solo tienen `monto`).
      Gastos por Excel en `app/gastos_excel.py` (plantilla, lectura, exportación con las mismas columnas),
      rutas `GET /obras/{id}/gastos/plantilla.xlsx` y `POST /obras/{id}/gastos/importar`, pantalla
      `ImportarGastos`. Migración `d7f2b9c40e15`. 93 tests.
- [x] Lista de precios de insumos (pantalla "Precios", `Insumo`, `rutas/insumos.py`): el dueño agrega, cambia,
      quita o pega desde Excel (Nombre, Unidad, Precio, Dónde se compra); el encargado la consulta. Al registrar
      un gasto se elige el insumo (llena unidad, precio y tipo; `Gasto.insumo_id`) y se puede guardar el precio
      pagado como nuevo. El cronograma sugiere la lista al escribir materiales. Gastos corregibles
      (`PUT /gastos/{id}`; dueño: todos, encargado: los suyos; `editado_en`/`editado_por`). La cola sin señal
      también guarda si el servidor responde 5xx. Interfaz con palabras de obra (trabajo, etapa, ritmo,
      rendimiento de la plata) en vez de partida/fase/SPI/CPI. Migración `c5a1d9e7f302`. 100 tests.
- [ ] Prueba en celular real (al sol, con señal débil) antes de pasar el link a constructores.
- [ ] Fase 3: piloto con 2 constructores → docs/piloto.md
- Entorno local: `backend/.venv` (`pip install -r requirements-dev.txt`), `iniciar.bat`; demo con
  `python -m app.datos_demo` (demo@verdadcontable.bo / demo1234 · encargado 70000000 / PIN 123456).

## Publicación (Render)
- Blueprint `render.yaml`: servicio web `verdad-contable` (Docker, Starter, Virginia) + Postgres
  `verdad-contable-db` (basic-256mb, PG 17) + disco de 1 GB en `/data` (fotos). ~US$13–14/mes.
- Se publica solo al hacer push a `main` si pasa GitHub Actions (`autoDeployTrigger: checksPass`).
- Variables: `DATABASE_URL` (de la base), `CLAVE_SECRETA` (generada por Render), `ENTORNO=produccion`,
  `CARPETA_FOTOS`.
- Soporte: clave temporal de un dueño → Render → Shell → `python -m app.cambiar_clave correo`.
- La API key de Render **nunca** va en el repo ni en este archivo; se usa como variable de entorno
  `RENDER_API_KEY` fuera del proyecto.
- Orden pendiente: 1) prueba en celular real 2) R2 (fotos y respaldos), correo con Brevo y recuperación de
  clave, términos, anti-abuso, borrar cuenta 3) cobros (Bs 140/mes, QR, activación manual en panel admin)
  4) dominio propio, Sentry + UptimeRobot, demo 5) abrir al público.
