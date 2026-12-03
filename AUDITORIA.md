# Auditoria CLER Ventas (03/12/2026)

Revision como tester, como diseno UX/UI y como gestion de datos/parametrizacion. Prioridad: P0 afecta la veracidad del numero, P1 afecta el uso diario, P2 mejora.
Estado: HECHO = ya esta en main; PENDIENTE = recomendado, no implementado.

## 1. Datos y parametrizacion (lo que mas pesa)
| # | Hallazgo | Prioridad | Estado |
|---|---|---|---|
| D1 | La fuente de verdad no esta definida: el reporte de referencia (Edgar) sale de PEDIDOS confirmados por fecha de pedido y vendedor del pedido; la app calcula FACTURAS por fecha de factura y vendedor de la factura. Los totales no pueden coincidir. | P0 | PENDIENTE (decision del negocio; se puede ofrecer selector de fuente) |
| D2 | Moneda: se suma `price_subtotal`, que en Odoo viene en la moneda de la factura. Si hay facturas en USD el total mezcla monedas. Verificar con Odoo y, de ser asi, usar importe en moneda de la empresa (`balance`) o convertir. [VERIFICAR] | P0 | PENDIENTE |
| D3 | Empresa: sin `ODOO_COMPANY_ID` se suman todas las empresas del grupo. La referencia usa solo Equipos Coreanos. | P0 | PENDIENTE (variable de Railway) |
| D4 | Vendedor identificado por nombre (texto). Un cambio de nombre o un homonimo rompe metas y reglas. Usar el id de Odoo (`invoice_user_id`) y mostrar el nombre. | P1 | PENDIENTE |
| D5 | Reglas por "cliente" comparan por coincidencia parcial del nombre (ej. regla "RAIKER" tambien excluye otros nombres que la contengan). Cambiar a id de cliente o a coincidencia exacta con confirmacion. | P1 | PENDIENTE |
| D6 | Umbrales de anomalias (monto minimo, meses de historial, meses sin compra) viven en variables de entorno o en la pantalla. Llevarlos a una tabla editable en Administracion con bitacora. | P1 | PARCIAL (ANOMALIA_MONTO_MIN, parametros por pantalla) |
| D7 | Las reglas de exclusion no tienen vigencia (desde/hasta). Un cambio hoy altera meses cerrados. | P1 | PENDIENTE |
| D8 | Notas de credito: se restan en el mes de la nota, no en el de la factura original. Puede deformar un mes. Definir criterio. | P1 | PENDIENTE (decision) |
| D9 | Catalogo contra Odoo: los codigos que no estan en el catalogo caen en "SIN CATEGORIA". | P1 | HECHO: alerta "Catalogo incompleto" en Monitoreo |
| D10 | Anticipos: se excluye el producto con codigo `anticipo`. Confirmar el codigo real y si hay mas. | P1 | HECHO (CODIGOS_ANTICIPO) |
| D11 | Metas solo por vendedor y mes; no por division/marca. | P2 | PENDIENTE |

## 2. Tester (calidad y robustez)
| # | Hallazgo | Prioridad | Estado |
|---|---|---|---|
| T1 | Sin cache: cada pestana y cada usuario volvia a leer Odoo. | P0 | HECHO: cache en memoria (10 min mes en curso, 6 h meses cerrados), un solo viaje por consulta simultanea, boton "Releer Odoo" |
| T2 | Lecturas de lineas en serie. | P1 | HECHO: hasta 3 en paralelo |
| T3 | Login sin freno contra adivinar contrasenas. | P1 | HECHO: 8 fallos = bloqueo 10 min por usuario |
| T4 | Los errores de Odoo se devuelven tal cual al navegador (puede filtrar detalles internos). | P1 | PENDIENTE: registrar en log y mostrar mensaje generico |
| T5 | Todas las pruebas usan Odoo simulado. Los nombres de campos v19 no se han confirmado contra la base real. | P0 | PENDIENTE: correr contra Odoo y comparar un mes cerrado |
| T6 | Cache y freno de login viven en memoria del proceso: si Railway escala a mas de una replica no se comparten. | P2 | PENDIENTE (hoy hay una replica) |
| T7 | CORS abierto (la autenticacion va por cabecera, sin cookies). | P2 | PENDIENTE: CORS_ESTRICTO=1 con la URL del front cuando estabilice |
| T8 | No hay pruebas automaticas del frontend. | P2 | PENDIENTE |
| T9 | Lecturas completas de Odoo sin paginar; un mes muy grande puede tardar o gastar memoria. | P2 | PENDIENTE: paginar y usar read_group donde las reglas no necesiten codigo |
| T10 | Montos con coma flotante; diferencias de centavos al sumar. | P2 | PENDIENTE: Decimal en la agregacion |
| T11 | Desborde horizontal en movil por los botones de segmento. | P1 | HECHO |

## 3. UX/UI y navegacion
| # | Hallazgo | Prioridad | Estado |
|---|---|---|---|
| U1 | Seis pestanas planas; el periodo se volvia a capturar en cada una. | P1 | HECHO: 4 entradas (Monitoreo, Cumplimiento, Clientes, Categorias y flujo) y filtros que se recuerdan en la sesion |
| U2 | Tablas largas sin busqueda ni orden. | P1 | HECHO en Monitoreo y Flujo (busqueda, orden, mostrar mas); falta en Clientes por zona y Categorias |
| U3 | Campo "Vendedor" de texto libre: hay que escribir el nombre exacto. | P1 | PENDIENTE: lista desplegable con los vendedores |
| U4 | Selectores de mes muestran el mes en el idioma del navegador ("December 2026"). | P2 | PENDIENTE: selector propio en espanol |
| U5 | Controles de 32 px en los segmentos (el estandar pide 36). | P1 | HECHO |
| U6 | Sin atajos de periodo (mes anterior, mismo mes del ano pasado, acumulado del ano). | P2 | PENDIENTE |
| U7 | Grafica de tendencia: el detalle solo aparece al pasar el mouse; no es accesible con teclado. Tiene tabla alterna. | P2 | PENDIENTE (puntos enfocables) |
| U8 | Sin vista imprimible/PDF ni enlace para compartir una vista exacta. | P2 | PENDIENTE (parametros en la URL) |
| U9 | KPIs desbordaban en pantallas chicas. | P1 | HECHO |

## 4. Nuevo en esta entrega
- Monitoreo de ventas: venta del mes contra el anterior, clientes activos, nuevos, reactivados, dejaron de comprar, compran menos y alertas; tendencia de 6 a 12 meses.
- Alertas: venta de un vendedor fuera de lo normal (z-score contra meses previos), compra atipica de un cliente, notas de credito altas, catalogo incompleto, facturas sin vendedor, lineas en cero y concentracion en un cliente. Cada alerta indica severidad en palabras.
- Diagrama Sankey vendedor > division > marca con tabla alterna y detalle al enfocar un flujo.
- Cache de consultas a Odoo, lecturas en paralelo y freno de intentos de login.

## 5. Orden recomendado
1. D1, D2, D3, T5 (veracidad del numero): decidir fuente, confirmar moneda y empresa, correr contra Odoo real.
2. D4, D5, U3 (vendedor y cliente por id y listas desplegables).
3. D6, D7, D8 (parametros editables, vigencia, criterio de notas).
4. T4, T7 y el resto de P2.
