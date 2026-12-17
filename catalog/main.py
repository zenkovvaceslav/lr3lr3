import logging
import os
from contextlib import asynccontextmanager
from typing import Annotated

import psycopg
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

DATABASE_URL = os.environ["DATABASE_URL"]
MAX_QUANTITY = 2_147_483_647  # Верхняя граница PostgreSQL INTEGER.
Quantity = Annotated[int, Field(ge=0, le=MAX_QUANTITY, strict=True)]
logger = logging.getLogger("uvicorn.error")


class QuantityUpdate(BaseModel):
    quantity: Quantity


class ItemIn(QuantityUpdate):
    name: str = Field(min_length=3, max_length=100)


@asynccontextmanager
async def lifespan(app: FastAPI):
    with psycopg.connect(DATABASE_URL, connect_timeout=3) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                name VARCHAR(100) NOT NULL,
                quantity INTEGER NOT NULL CHECK (quantity >= 0)
            )
        """)
    yield


app = FastAPI(title="Каталог оборудования", lifespan=lifespan)


@app.exception_handler(psycopg.OperationalError)
async def database_unavailable(request: Request, error: psycopg.OperationalError):
    logger.warning("База каталога недоступна (%s)", type(error).__name__)
    return JSONResponse(
        status_code=503,
        content={"detail": "Данные каталога временно недоступны"},
    )


@app.get("/healthz")
def healthz():
    with psycopg.connect(DATABASE_URL, connect_timeout=3) as conn:
        conn.execute("SELECT 1")
    return {"status": "ok"}


@app.get("/items")
def list_items(min_quantity: Annotated[int, Query(ge=0, le=MAX_QUANTITY)] = 0):
    with psycopg.connect(DATABASE_URL, connect_timeout=3, row_factory=dict_row) as conn:
        return conn.execute(
            "SELECT id, name, quantity FROM items WHERE quantity >= %s ORDER BY id",
            (min_quantity,),
        ).fetchall()


@app.post("/items", status_code=201)
def create_item(item: ItemIn):
    with psycopg.connect(DATABASE_URL, connect_timeout=3, row_factory=dict_row) as conn:
        return conn.execute(
            "INSERT INTO items (name, quantity) VALUES (%s, %s) "
            "RETURNING id, name, quantity",
            (item.name, item.quantity),
        ).fetchone()


@app.patch("/items/{item_id}")
def update_quantity(item_id: int, update: QuantityUpdate):
    with psycopg.connect(DATABASE_URL, connect_timeout=3, row_factory=dict_row) as conn:
        item = conn.execute(
            "UPDATE items SET quantity = %s WHERE id = %s RETURNING id, name, quantity",
            (update.quantity, item_id),
        ).fetchone()
        if item is None:
            raise HTTPException(status_code=404, detail="Оборудование не найдено")
        return item
