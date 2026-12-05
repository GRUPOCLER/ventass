import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import os
from contextlib import asynccontextmanager
from sqlalchemy import select
from database import Base, engine, AsyncSessionLocal
from models import Usuario
from auth import hashear
from routers import analitica, reporte, odoo, auth as r_auth, catalogo, metas, reglas, reportes, importar
from services import ventas as _ventas

@asynccontextmanager
async def lifespan(app):
    async with engine.begin() as c:
        await c.run_sync(Base.metadata.create_all)
    await _admins_de_entorno()
    yield


async def _admins_de_entorno():
    """Recuperacion de acceso: los usuarios en ADMIN_USUARIOS existen y son administradores.
    Si no existen se crean con la clave de ADMIN_PASSWORD_INICIAL (solo si esa variable esta definida)."""
    lista = [x.strip().lower() for x in os.getenv("ADMIN_USUARIOS", "").split(",") if x.strip()]
    clave = os.getenv("ADMIN_PASSWORD_INICIAL", "")
    async with AsyncSessionLocal() as db:
        for nombre in lista:
            u = (await db.execute(select(Usuario).where(Usuario.usuario == nombre))).scalar_one_or_none()
            if u:
                u.rol, u.activo = "admin", True
            elif len(clave) >= 8:
                db.add(Usuario(usuario=nombre, nombre=nombre, rol="admin", password_hash=hashear(clave), activo=True))
        await db.commit()


app = FastAPI(title="CLER Ventas", version="0.1.0", lifespan=lifespan)

def _origenes():
    """CORS_ORIGINS: lista separada por comas. Tolera espacios, comillas y diagonal final (el navegador manda el origen sin diagonal)."""
    crudo = os.getenv("CORS_ORIGINS", "*")
    lista = [o.strip().strip("\"'").rstrip("/") for o in crudo.replace(";", ",").split(",")]
    lista = [o for o in lista if o]
    return ["*"] if (not lista or "*" in lista) else lista


origenes = _origenes()
print(f"[cors] origenes permitidos: {origenes} (variable CORS_ORIGINS={os.getenv('CORS_ORIGINS', '<no definida>')!r})", flush=True)
# Se permite cualquier origen mientras se estabiliza el despliegue: la autenticacion va en la cabecera Authorization (sin cookies).
# Para restringir despues: CORS_ESTRICTO=1 y CORS_ORIGINS=<url del front>.
if os.getenv("CORS_ESTRICTO") == "1":
    app.add_middleware(CORSMiddleware, allow_origins=origenes, allow_methods=["*"], allow_headers=["*"])
else:
    app.add_middleware(CORSMiddleware, allow_origin_regex=".*", allow_methods=["*"], allow_headers=["*"])
    print("[cors] modo abierto (CORS_ESTRICTO no activo)", flush=True)

@app.middleware("http")
async def _interco(request, call_next):
    """?interco=1 hace que los reportes cuenten tambien las ventas intercompania importadas."""
    tok = _ventas.INTERCO.set(request.query_params.get("interco", "").lower() in ("1", "true", "si"))
    try:
        return await call_next(request)
    finally:
        _ventas.INTERCO.reset(tok)


app.include_router(importar.router, prefix="/api/importar", tags=["importar"])
app.include_router(odoo.router, prefix="/api/odoo", tags=["odoo"])
app.include_router(r_auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(catalogo.router, prefix="/api/catalogo", tags=["catalogo"])
app.include_router(metas.router, prefix="/api/metas", tags=["metas"])
app.include_router(reglas.router, prefix="/api/reglas", tags=["reglas"])
app.include_router(reportes.router, prefix="/api/reportes", tags=["reportes"])
app.include_router(analitica.router, prefix="/api/analitica", tags=["analitica"])
app.include_router(reporte.router, prefix="/api/analitica", tags=["reporte"])


@app.get("/")
async def raiz():
    return {"sistema": "CLER Ventas", "version": "0.1.0", "status": "ok"}
