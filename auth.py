import os, hashlib, hmac, secrets
from datetime import datetime, timedelta
from typing import Optional
from fastapi import Depends, HTTPException, Header
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from database import get_db
from models import Usuario, Bitacora

SECRET_KEY = os.getenv("JWT_SECRET", "")
ALGORITHM = "HS256"
TOKEN_HORAS = int(os.getenv("TOKEN_HORAS", "8"))
ROLES = ("admin", "jefe", "vendedor")


def hashear(password: str) -> str:
    sal = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), sal.encode(), 200_000).hex()
    return f"pbkdf2${sal}${h}"


def verificar(password: str, guardado: str) -> bool:
    try:
        _, sal, h = guardado.split("$")
    except ValueError:
        return False
    return hmac.compare_digest(hashlib.pbkdf2_hmac("sha256", password.encode(), sal.encode(), 200_000).hex(), h)


def crear_token(usuario: str) -> str:
    if not SECRET_KEY:
        raise HTTPException(503, "JWT_SECRET no está configurado en el servidor.")
    return jwt.encode({"sub": usuario, "exp": datetime.utcnow() + timedelta(hours=TOKEN_HORAS)}, SECRET_KEY, algorithm=ALGORITHM)


async def bitacora(db: AsyncSession, usuario: str, accion: str, detalle: str = ""):
    db.add(Bitacora(usuario=usuario, accion=accion, detalle=detalle[:2000]))
    await db.commit()


async def usuario_actual(authorization: Optional[str] = Header(None), db: AsyncSession = Depends(get_db)) -> Usuario:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Falta iniciar sesión.")
    try:
        sub = jwt.decode(authorization[7:], SECRET_KEY, algorithms=[ALGORITHM]).get("sub")
    except JWTError:
        raise HTTPException(401, "Sesión inválida o vencida.")
    u = (await db.execute(select(Usuario).where(Usuario.usuario == sub))).scalar_one_or_none()
    if not u or not u.activo:
        raise HTTPException(401, "Usuario inactivo.")
    return u


def requiere(*roles):
    async def dep(u: Usuario = Depends(usuario_actual)) -> Usuario:
        if u.rol not in roles:
            raise HTTPException(403, "No tienes permiso para esta acción.")
        return u
    return dep


solo_admin = requiere("admin")
jefe_o_admin = requiere("admin", "jefe")
