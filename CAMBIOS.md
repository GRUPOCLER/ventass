## Esqueleto inicial
- FastAPI + Postgres, despliegue en Railway (Procfile, railway.toml).
- Cliente Odoo de solo lectura configurado por variables de entorno; bloquea cualquier metodo que no sea de consulta. GET /api/odoo/estado para diagnosticar.

## Usuarios, catalogo, metas y reglas
- Login propio (roles admin, jefe, vendedor). `ADMIN_USUARIOS` + `ADMIN_PASSWORD_INICIAL` crean/recuperan administradores al arrancar.
- Catalogo de categorias por codigo: carga Excel/CSV, rechaza codigos con categorias en conflicto, conserva el codigo original y cruza sin importar mayusculas. "Ningun fabricante" se guarda como "Sin marca".
- Metas por vendedor y mes: plantilla de Excel descargable y carga que actualiza sin duplicar; si una fila trae error no se carga nada.
- Reglas de exclusion por vendedor ("*" = todos): cliente, codigo, marca, division, grupo o etiqueta; efecto "todo" o solo "piezas" (flete). Todo cambio queda en bitacora.
