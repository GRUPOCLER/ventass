# CLER Ventas

Reportes de ventas por vendedor para el area comercial de Grupo CLER. Sistema separado del Sistema Operativo (almacen).
**Odoo es solo lectura**: este proyecto nunca escribe en Odoo.

## Stack
FastAPI + SQLAlchemy async + Postgres (backend, este repo) · React + Vite (frontend, se agrega en `frontend/`).

## Variables en Railway (ver `.env.example`)
| Variable | Para que |
|---|---|
| `DATABASE_URL` | Postgres propio de este proyecto |
| `JWT_SECRET` | firma de sesiones |
| `ADMIN_USUARIOS` | usuarios que entran como administrador (recuperacion de acceso) |
| `ODOO_URL`, `ODOO_DB`, `ODOO_LOGIN`, `ODOO_API_KEY` | conexion de solo lectura a Odoo (usuario tecnico) |
| `ODOO_TIMEOUT` | segundos de espera (opcional, 60) |
| `CORS_ORIGINS` | origen(es) del frontend |

Revisar la conexion a Odoo: `GET /api/odoo/estado` (no muestra valores, solo si faltan variables, version y login).

## Pruebas
`python3 tests/t_odoo.py`, `python3 tests/t_cors.py`, `python3 tests/t_nucleo.py` y `python3 tests/t_reportes.py` (las dos ultimas necesitan un Postgres local; ver DATABASE_URL dentro de cada archivo).
