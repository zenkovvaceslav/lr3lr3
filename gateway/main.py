import logging
import os
from contextlib import asynccontextmanager
from typing import Annotated

import httpx
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

CATALOG_URL = os.getenv("CATALOG_URL", "http://catalog:8000")
MAX_QUANTITY = 2_147_483_647
Quantity = Annotated[int, Field(ge=0, le=MAX_QUANTITY, strict=True)]
logger = logging.getLogger("uvicorn.error")


class QuantityUpdate(BaseModel):
    quantity: Quantity


class ItemIn(QuantityUpdate):
    name: str = Field(min_length=3, max_length=100)


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with httpx.AsyncClient(base_url=CATALOG_URL, timeout=5.0, trust_env=False) as client:
        app.state.catalog_client = client
        yield


app = FastAPI(title="Учёт оборудования", lifespan=lifespan)


async def request_catalog(
    request: Request,
    method: str,
    path: str,
    *,
    params: dict[str, int] | None = None,
    payload: dict[str, object] | None = None,
) -> tuple[int, object]:
    client: httpx.AsyncClient = request.app.state.catalog_client
    try:
        response = await client.request(method, path, params=params, json=payload)
    except httpx.TimeoutException as error:
        logger.warning("Истёк тайм-аут запроса к каталогу (%s)", type(error).__name__)
        raise HTTPException(status_code=503, detail="Каталог не ответил вовремя") from error
    except (httpx.ProtocolError, httpx.DecodingError) as error:
        logger.warning("Ошибка чтения ответа каталога (%s)", type(error).__name__)
        raise HTTPException(status_code=502, detail="Некорректный ответ каталога") from error
    except httpx.RequestError as error:
        logger.warning("Запрос к каталогу не выполнен (%s)", type(error).__name__)
        raise HTTPException(status_code=503, detail="Сервис каталога недоступен") from error

    if response.status_code == 503:
        logger.warning("Каталог сообщил о недоступности (HTTP 503)")
        raise HTTPException(status_code=503, detail="Сервис каталога недоступен")
    if not response.is_success and response.status_code not in (404, 422):
        logger.warning("Каталог вернул неожиданный HTTP %s", response.status_code)
        raise HTTPException(status_code=502, detail="Некорректный ответ каталога")
    try:
        return response.status_code, response.json()
    except ValueError as error:
        logger.warning("Каталог вернул ответ без корректного JSON")
        raise HTTPException(status_code=502, detail="Некорректный ответ каталога") from error


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/api/items")
async def list_items(
    request: Request, min_quantity: Annotated[int, Query(ge=0, le=MAX_QUANTITY)] = 0,
):
    code, data = await request_catalog(
        request, "GET", "/items", params={"min_quantity": min_quantity},
    )
    return JSONResponse(status_code=code, content=data)


@app.post("/api/items", status_code=201)
async def create_item(request: Request, item: ItemIn):
    code, data = await request_catalog(request, "POST", "/items", payload=item.model_dump())
    return JSONResponse(status_code=code, content=data)


@app.patch("/api/items/{item_id}")
async def update_quantity(request: Request, item_id: int, update: QuantityUpdate):
    code, data = await request_catalog(
        request, "PATCH", f"/items/{item_id}", payload=update.model_dump(),
    )
    return JSONResponse(status_code=code, content=data)


@app.get("/api/status", responses={503: {"description": "Каталог недоступен"}})
async def system_status(request: Request):
    try:
        code, data = await request_catalog(request, "GET", "/healthz")
        if code == 200 and data == {"status": "ok"}:
            return {"gateway": "ok", "catalog": "ok"}
    except HTTPException:
        pass
    return JSONResponse(
        status_code=503,
        content={"gateway": "ok", "catalog": "unavailable"},
    )
