import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from routers import odoo

app = FastAPI(title="CLER Ventas", version="0.1.0")

origenes = [o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origenes, allow_methods=["*"], allow_headers=["*"])

app.include_router(odoo.router, prefix="/api/odoo", tags=["odoo"])


@app.get("/")
async def raiz():
    return {"sistema": "CLER Ventas", "version": "0.1.0", "status": "ok"}
