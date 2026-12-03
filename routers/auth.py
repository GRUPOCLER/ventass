from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from database import get_db
from models import Usuario
from auth import hashear, verificar, crear_token, usuario_actual, solo_admin, bitacora, ROLES

router = APIRouter()


def _ser(u: Usuario) -> dict:
    return {"usuario": u.usuario, "nombre": u.nombre or u.usuario, "email": u.email or "", "rol": u.rol,
            "vendedor_odoo": u.vendedor_odoo or "", "activo": bool(u.activo)}


_FALLOS: dict = {}   # usuario -> [timestamps de intentos fallidos]; freno simple contra adivinar contrasenas
MAX_FALLOS, VENTANA_S = 8, 600


def _bloqueado(ent: str) -> bool:
    import time
    t = [x for x in _FALLOS.get(ent, []) if time.time() - x < VENTANA_S]
    _FALLOS[ent] = t
    return len(t) >= MAX_FALLOS


@router.post("/login")
async def login(body: dict, db: AsyncSession = Depends(get_db)):
    import time
    ent = str(body.get("usuario", "")).strip().lower()
    if _bloqueado(ent):
        raise HTTPException(429, "Demasiados intentos. Espera 10 minutos e inténtalo de nuevo.")
    u = (await db.execute(select(Usuario).where((Usuario.usuario == ent) | (func.lower(Usuario.email) == ent)))).scalar_one_or_none()
    if not u or not u.activo or not verificar(str(body.get("password", "")), u.password_hash):
        _FALLOS.setdefault(ent, []).append(time.time())
        raise HTTPException(401, "Usuario o contraseña incorrectos.")
    _FALLOS.pop(ent, None)
    u.ultimo_acceso = datetime.utcnow()
    await db.commit()
    return {"token": crear_token(u.usuario), **_ser(u)}


@router.get("/yo")
async def yo(u: Usuario = Depends(usuario_actual)):
    return _ser(u)


@router.get("/usuarios")
async def usuarios(db: AsyncSession = Depends(get_db), a: Usuario = Depends(solo_admin)):
    return [_ser(u) for u in (await db.execute(select(Usuario).order_by(Usuario.usuario))).scalars()]


@router.post("/usuarios")
async def guardar_usuario(body: dict, db: AsyncSession = Depends(get_db), a: Usuario = Depends(solo_admin)):
    nombre_u = str(body.get("usuario", "")).strip().lower()
    rol = body.get("rol", "vendedor")
    if not nombre_u or rol not in ROLES:
        raise HTTPException(400, "Usuario y rol (admin, jefe o vendedor) son obligatorios.")
    if rol == "vendedor" and not str(body.get("vendedor_odoo", "")).strip():
        raise HTTPException(400, "Un vendedor necesita el nombre con el que aparece en Odoo.")
    u = (await db.execute(select(Usuario).where(Usuario.usuario == nombre_u))).scalar_one_or_none()
    nuevo = u is None
    if nuevo:
        if len(str(body.get("password", ""))) < 8:
            raise HTTPException(400, "La contraseña debe tener al menos 8 caracteres.")
        u = Usuario(usuario=nombre_u, password_hash=hashear(body["password"]))
        db.add(u)
    elif body.get("password"):
        if len(body["password"]) < 8:
            raise HTTPException(400, "La contraseña debe tener al menos 8 caracteres.")
        u.password_hash = hashear(body["password"])
    u.nombre = body.get("nombre") or u.nombre
    u.email = body.get("email") or u.email
    u.rol = rol
    u.vendedor_odoo = (body.get("vendedor_odoo") or "").strip() or None
    u.activo = bool(body.get("activo", True))
    await db.commit()
    await bitacora(db, a.usuario, "USUARIO_NUEVO" if nuevo else "USUARIO_EDITADO", f"{nombre_u} ({rol})")
    return _ser(u)
