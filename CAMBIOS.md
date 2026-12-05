## Esqueleto inicial
- FastAPI + Postgres, despliegue en Railway (Procfile, railway.toml).
- Cliente Odoo de solo lectura configurado por variables de entorno; bloquea cualquier metodo que no sea de consulta. GET /api/odoo/estado para diagnosticar.

## Usuarios, catalogo, metas y reglas
- Login propio (roles admin, jefe, vendedor). `ADMIN_USUARIOS` + `ADMIN_PASSWORD_INICIAL` crean/recuperan administradores al arrancar.
- Catalogo de categorias por codigo: carga Excel/CSV, rechaza codigos con categorias en conflicto, conserva el codigo original y cruza sin importar mayusculas. "Ningun fabricante" se guarda como "Sin marca".
- Metas por vendedor y mes: plantilla de Excel descargable y carga que actualiza sin duplicar; si una fila trae error no se carga nada.
- Reglas de exclusion por vendedor ("*" = todos): cliente, codigo, marca, division, grupo o etiqueta; efecto "todo" o solo "piezas" (flete). Todo cambio queda en bitacora.

## Reportes (backend)
- GET /api/reportes/cumplimiento?periodo=AAAA-MM: venta vs meta por vendedor, con y sin conceptos "solo piezas" (flete), faltante y resumen de lo excluido.
- GET /api/reportes/clientes-zona?periodo_a=&periodo_b=: clientes por zona (etiqueta del cliente) comparando dos periodos; marca Nuevo / Sin compra.
- Fuente: facturas de cliente publicadas por fecha de factura, subtotal sin IVA. Notas de credito apagadas por defecto (`notas_credito=true` las resta).
- Vendedor solo ve lo suyo; jefe y admin ven todos. Variables opcionales: `ZONAS_ETIQUETAS` (etiquetas que cuentan como zona) y `ODOO_COMPANY_ID`.
- Nombres de campos de Odoo v19 sin validar contra la base real: probar con GET /api/odoo/estado y un reporte de un mes conocido.

## CORS
- CORS_ORIGINS tolera espacios, comillas, punto y coma y diagonal final. Un origen que no esta en la lista recibe 400 en el OPTIONS (preflight): es lo que se ve en el log cuando el login falla desde el navegador.

## Filtros base del reporte
- Estado: solo publicadas (excluye borrador y cancelado).
- Tipo: factura de cliente (out_invoice) y nota de credito de cliente (out_refund, se resta). Por defecto restar notas = si.
- Fecha de factura dentro del mes elegido.
- Se excluye el producto con codigo "anticipo" (variable CODIGOS_ANTICIPO).

## Reporte categorias
GET /api/reportes/categorias: division, grupo y marca en dos periodos; total igual a Cumplimiento.

## Ya no asignados
GET /api/reportes/ya-no-asignados: clientes historicos del vendedor con otro vendedor actual (res.partner.user_id); montos de todos los vendedores.

## Auditoria
Ver AUDITORIA.md. Variables nuevas: ANOMALIA_MONTO_MIN (default 20000), CODIGOS_ANTICIPO (default anticipo), CORS_ESTRICTO.

## Equipo de ventas
Se lee account.move.team_id si existe (fields_get); si no, todo cae en SIN EQUIPO. GET /api/reportes/filtros lista vendedores y equipos. Parametro equipo en todos los reportes; agrupar=equipo en flujo; Cumplimiento devuelve filas y equipos.

## Reporte narrativo
GET /api/analitica/reporte?periodos=AAAA-MM,...&comparar=anterior,anio&audiencia=dg|dc|vend. Hasta 12 meses; periodo anterior = mismos meses desplazados la cantidad de meses del rango; anio anterior = 12 meses atras. Un vendedor siempre recibe su propio reporte.

## Importacion de ventas de otro ERP
- POST /api/importar/ventas (Excel/CSV nivel linea): reemplaza lo ya cargado de la misma sociedad y mes. Guarda costo, fabricante, grupo, tipo de cliente, estado y ciudad.
- Equivalencias de vendedor (GET/PUT /api/importar/vendedores): nombre del otro ERP -> vendedor y equipo. Sin equivalencia: SIN ASIGNAR.
- Intercompania: se guarda marcada y queda fuera de los reportes salvo ?interco=1 (middleware que fija el contexto).
- lineas_facturas = Odoo (cache) + importadas (siempre frescas). Marca y grupo del archivo se usan si el catalogo no los tiene. Notas de credito = lineas negativas.
- Pruebas: tests/t_importar.py.

## Asignacion de ventas importadas por cliente
- Tabla asignacion_cliente (nombre normalizado sin acentos ni "S.A. DE C.V."): la cartera manda sobre el vendedor que trae el archivo; sin asignacion se usa la equivalencia de vendedor; sin ninguna = SIN ASIGNAR.
- GET /api/importar/clientes (con venta, vendedor del archivo y asignacion), PUT /clientes y /clientes/lote, POST /clientes/sugerir (coincidencias contra res.partner.user_id de Odoo: exacta o parecida; no guarda), plantillas GET /ventas/plantilla y /clientes/plantilla, POST /clientes/cargar.
- Coincidencia parecida exige los mismos numeros en el nombre (CLIENTE 1 no es CLIENTE 3). La plantilla de ventas no trae filas de ejemplo.
