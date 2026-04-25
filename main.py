"""
POS MVP - Todo en un solo archivo
==================================
Version A: sin BaseModel (dicts puros, más simple)
Version B: con BaseModel (validación Pydantic, más robusto)

Para correr:
    pip install fastapi uvicorn supabase python-dotenv
    uvicorn main:app --reload

Variables de entorno (.env):
    SUPABASE_URL=https://xxxx.supabase.co
    SUPABASE_KEY=your-service-role-key
"""

import os
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from supabase import create_client

# ─────────────────────────────────────────────
# CONEXIÓN A SUPABASE
# ─────────────────────────────────────────────

supabase = create_client(
    "https://jnyvnoafujslosujrwym.supabase.co",
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImpueXZub2FmdWpzbG9zdWpyd3ltIiwicm9sZSI6ImFub24iLCJpYXQiOjE3NzM4ODQwNTAsImV4cCI6MjA4OTQ2MDA1MH0.Azl7WtptsqxZEzVVDkuEjAlCfJbeCbblLZHC-SdgXJw"
)

# ─────────────────────────────────────────────
# APP
# ─────────────────────────────────────────────
app = FastAPI(title="POS MVP")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Vite dev server
    allow_methods=["*"],
    allow_headers=["*"],
)


# =============================================================
# VERSION A — SIN BASEMODEL (dicts puros)
# El problema: FastAPI no valida nada. Si el frontend manda
# price="hola" o se olvida de un campo, el error llega a Supabase
# y el mensaje es confuso. Pero funciona perfecto para un MVP rápido.
# =============================================================

# ── PRODUCTS ──────────────────────────────────────────────────

@app.get("/api/products")
def get_products():
    res = supabase.table("products").select("*").order("name").execute()
    return res.data


@app.get("/api/products/{product_id}")
def get_product(product_id: int):
    res = supabase.table("products").select("*").eq("id", product_id).single().execute()
    if not res.data:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    return res.data


@app.post("/api/products", status_code=201)
def create_product(product: dict):
    # product llega como dict: {"name": "...", "price": 8500, "stock": 10, "category": "..."}
    res = supabase.table("products").insert(product).execute()
    return res.data[0]


@app.patch("/api/products/{product_id}")
def update_product(product_id: int, data: dict):
    res = supabase.table("products").update(data).eq("id", product_id).execute()
    if not res.data:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    return res.data[0]


@app.patch("/api/products/{product_id}/stock")
def adjust_stock(product_id: int, delta: int):
    # delta positivo = entrada de mercancía, negativo = salida manual
    product = get_product(product_id)
    new_stock = product["stock"] + delta
    if new_stock < 0:
        raise HTTPException(status_code=400, detail="Stock insuficiente")
    res = supabase.table("products").update({"stock": new_stock}).eq("id", product_id).execute()
    return res.data[0]


@app.delete("/api/products/{product_id}", status_code=204)
def delete_product(product_id: int):
    supabase.table("products").delete().eq("id", product_id).execute()


# ── SALES ─────────────────────────────────────────────────────

@app.get("/api/sales")
def get_sales(limit: int = 50):
    res = supabase.table("sales").select("*").order("created_at", desc=True).limit(limit).execute()
    return res.data


@app.get("/api/sales/{sale_id}")
def get_sale(sale_id: int):
    res = supabase.table("sales").select("*").eq("id", sale_id).single().execute()
    if not res.data:
        raise HTTPException(status_code=404, detail="Venta no encontrada")
    return res.data


@app.post("/api/sales", status_code=201)
def create_sale(sale: dict):
    """
    sale espera este formato (dict):
    {
        "items": [
            {"product_id": 1, "product_name": "Shampoo", "price": 8500, "qty": 2}
        ],
        "cash_received": 20000   # opcional
    }
    """
    items = sale.get("items", [])
    if not items:
        raise HTTPException(status_code=400, detail="La venta debe tener al menos un ítem")

    # Validar stock de cada producto
    for item in items:
        res = supabase.table("products").select("stock, name").eq("id", item["product_id"]).single().execute()
        if not res.data:
            raise HTTPException(status_code=404, detail=f"Producto {item['product_id']} no encontrado")
        if res.data["stock"] < item["qty"]:
            raise HTTPException(
                status_code=400,
                detail=f"Stock insuficiente para '{res.data['name']}': hay {res.data['stock']}, pediste {item['qty']}"
            )

    # Calcular totales
    subtotal      = sum(item["price"] * item["qty"] for item in items)
    cash_received = sale.get("cash_received")
    change        = (cash_received - subtotal) if cash_received else None

    if cash_received and cash_received < subtotal:
        raise HTTPException(status_code=400, detail="Efectivo insuficiente")

    # Descontar stock
    for item in items:
        res = supabase.table("products").select("stock").eq("id", item["product_id"]).single().execute()
        new_stock = res.data["stock"] - item["qty"]
        supabase.table("products").update({"stock": new_stock}).eq("id", item["product_id"]).execute()

    # Guardar venta
    sale_data = {
        "items":         items,
        "subtotal":      subtotal,
        "cash_received": cash_received,
        "change":        change,
    }
    res = supabase.table("sales").insert(sale_data).execute()
    return res.data[0]


# =============================================================
# VERSION B — CON BASEMODEL (Pydantic)
# Descomenta esta sección y comenta la Version A si quieres
# validación automática en los endpoints.
#
# ¿Por qué lo añadimos?
# Con `product: dict` FastAPI acepta CUALQUIER cosa.
# Con `product: ProductCreate` FastAPI valida tipos, campos
# requeridos y genera la documentación en /docs automáticamente.
# Si falta un campo → 422 Unprocessable Entity con mensaje claro.
# =============================================================

# from pydantic import BaseModel
# from typing import Optional
#
#
# class ProductCreate(BaseModel):
#     name: str
#     price: float
#     stock: int
#     category: str
#
# class ProductUpdate(BaseModel):
#     name:     Optional[str]   = None
#     price:    Optional[float] = None
#     stock:    Optional[int]   = None
#     category: Optional[str]   = None
#
# class SaleItem(BaseModel):
#     product_id:   int
#     product_name: str
#     price:        float
#     qty:          int
#
# class SaleCreate(BaseModel):
#     items:        list[SaleItem]
#     cash_received: Optional[float] = None
#
#
# # Luego los endpoints cambian solo la firma:
#
# @app.post("/api/products", status_code=201)
# def create_product(product: ProductCreate):          # ← ya no es dict
#     res = supabase.table("products").insert(product.model_dump()).execute()
#     return res.data[0]
#
# @app.post("/api/sales", status_code=201)
# def create_sale(sale: SaleCreate):                   # ← ya no es dict
#     items = [i.model_dump() for i in sale.items]
#     # ... el resto del código es idéntico
