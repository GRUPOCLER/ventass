from sqlalchemy import Column, Integer, String, Boolean, DateTime, Numeric, Text, UniqueConstraint, func
from database import Base


class Usuario(Base):
    __tablename__ = "usuarios"
    id = Column(Integer, primary_key=True, autoincrement=True)
    usuario = Column(String(60), unique=True, nullable=False, index=True)
    nombre = Column(String(120))
    email = Column(String(150))
    password_hash = Column(String(200), nullable=False)
    rol = Column(String(20), nullable=False, default="vendedor")   # admin | jefe | vendedor
    vendedor_odoo = Column(String(150))                              # nombre del vendedor en Odoo (rol vendedor)
    activo = Column(Boolean, default=True)
    creado_en = Column(DateTime, server_default=func.now())
    ultimo_acceso = Column(DateTime)


class CatProducto(Base):
    """Catalogo de categorias por codigo de producto (el DF CATEGORIAS ya depurado)."""
    __tablename__ = "cat_productos"
    codigo_n = Column(String(80), primary_key=True)     # codigo en mayusculas y sin espacios, para cruzar
    codigo = Column(String(80), nullable=False)         # codigo original
    descripcion = Column(String(300))
    tipo = Column(String(40))
    marca = Column(String(80), index=True)
    division = Column(String(60), index=True)
    grupo = Column(String(80))
    actualizado_en = Column(DateTime, server_default=func.now())


class Meta(Base):
    __tablename__ = "metas"
    __table_args__ = (UniqueConstraint("vendedor", "periodo", name="uq_meta_vendedor_periodo"),)
    id = Column(Integer, primary_key=True, autoincrement=True)
    vendedor = Column(String(150), nullable=False, index=True)
    periodo = Column(String(7), nullable=False, index=True)   # AAAA-MM
    monto = Column(Numeric(14, 2), nullable=False)
    actualizado_por = Column(String(60))
    actualizado_en = Column(DateTime, server_default=func.now())


class ReglaExclusion(Base):
    """Filtros de exclusion por vendedor ('*' = todos). Se aplican al calcular los reportes."""
    __tablename__ = "reglas_exclusion"
    id = Column(Integer, primary_key=True, autoincrement=True)
    vendedor = Column(String(150), nullable=False, default="*", index=True)
    tipo = Column(String(20), nullable=False)       # cliente | codigo | marca | division | grupo | etiqueta
    valor = Column(String(200), nullable=False)
    efecto = Column(String(20), nullable=False, default="todo")   # todo (monto y piezas) | piezas (solo piezas, p. ej. flete)
    nota = Column(String(300))
    activa = Column(Boolean, default=True)
    creado_por = Column(String(60))
    creado_en = Column(DateTime, server_default=func.now())


class Bitacora(Base):
    __tablename__ = "bitacora"
    id = Column(Integer, primary_key=True, autoincrement=True)
    usuario = Column(String(60), index=True)
    accion = Column(String(40))
    detalle = Column(Text)
    fecha = Column(DateTime, server_default=func.now())
