"""FastAPI application: REST API (market data, account, trading), static terminal page and WebSockets."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Body, FastAPI, Header, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from ..exness.errors import ApiError, ConfigError, TransportError, format_api_error
from .service import DeskService

STATIC_DIR = Path(__file__).resolve().parent / "static"


def _error_text(error: Exception) -> str:
    if isinstance(error, ApiError):
        return format_api_error(error)
    return str(error)


def _trading_response(call):
    try:
        return call()
    except ConfigError as error:
        return JSONResponse(status_code=400, content={"error": str(error)})
    except (ApiError, TransportError) as error:
        return JSONResponse(status_code=502, content={"error": _error_text(error)})


def create_app(service: DeskService) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await asyncio.to_thread(service.start)
        try:
            yield
        finally:
            await asyncio.to_thread(service.stop)

    app = FastAPI(
        title="SmartTrader Desk",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.service = service
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/health")
    def health():
        snap = service.quotes_snapshot()
        return {
            "status": "ok",
            "account_id": service.config.account_id,
            "watchlist": snap.get("watchlist", []),
            "feed": snap.get("feed", {}),
        }

    @app.get("/api/account")
    def account():
        try:
            return service.account_summary()
        except (ApiError, TransportError, ConfigError) as error:
            return JSONResponse(status_code=502, content={"error": _error_text(error)})

    @app.get("/api/instruments")
    def instruments():
        try:
            return service.instruments_payload()
        except (ApiError, TransportError, ConfigError) as error:
            return JSONResponse(status_code=502, content={"error": _error_text(error)})

    @app.get("/api/candles")
    def candles(
        instrument: str = Query(..., description="Instrument symbol, e.g. EURUSD"),
        timeframe: str = Query("H1", description="Candle timeframe, e.g. H1, H4, D1"),
        bars: int | None = Query(None, ge=1, le=5000, description="Number of candles to return"),
    ):
        try:
            return service.candles_payload(instrument, timeframe, bars)
        except ConfigError as error:
            return JSONResponse(status_code=400, content={"error": str(error)})
        except (ApiError, TransportError) as error:
            return JSONResponse(status_code=502, content={"error": _error_text(error)})

    @app.get("/api/quotes")
    def quotes():
        return service.quotes_snapshot()

    # -- trading -----------------------------------------------------------
    @app.get("/api/trading/state")
    def trading_state():
        return service.trading_state_payload()

    @app.post("/api/trading/positions", status_code=202)
    def trading_open_position(
        payload: dict = Body(...),
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ):
        return _trading_response(
            lambda: service.trading_open_position(payload, idempotency_key=idempotency_key)
        )

    @app.post("/api/trading/orders", status_code=202)
    def trading_place_order(
        payload: dict = Body(...),
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ):
        return _trading_response(
            lambda: service.trading_place_order(payload, idempotency_key=idempotency_key)
        )

    @app.patch("/api/trading/orders/{order_id}", status_code=202)
    def trading_modify_order(
        order_id: str,
        payload: dict = Body(...),
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ):
        return _trading_response(
            lambda: service.trading_modify_order(order_id, payload, idempotency_key=idempotency_key)
        )

    @app.delete("/api/trading/orders/{order_id}", status_code=202)
    def trading_cancel_order(
        order_id: str,
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ):
        return _trading_response(
            lambda: service.trading_cancel_order(order_id, idempotency_key=idempotency_key)
        )

    @app.delete("/api/trading/positions/{position_id}", status_code=202)
    def trading_close_position(
        position_id: str,
        volume: str | None = Query(None, description="Optional partial close volume"),
        price: str | None = Query(None, description="Optional requested close price"),
        deviation: str | None = Query(None, description="Optional maximum deviation in points"),
        close_by_position_id: str | None = Query(None, description="Opposite position id for close-by"),
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ):
        return _trading_response(
            lambda: service.trading_close_position(
                position_id, volume=volume, price=price, deviation=deviation,
                close_by_position_id=close_by_position_id, idempotency_key=idempotency_key,
            )
        )

    @app.get("/api/trading/operations/{operation_id}")
    def trading_operation_status(operation_id: str):
        return _trading_response(lambda: service.trading_operation_status(operation_id))

    @app.websocket("/ws/trading")
    async def trading_ws(websocket: WebSocket):
        await websocket.accept()
        try:
            while True:
                payload = await asyncio.to_thread(service.trading_state_payload)
                await websocket.send_json({"type": "trading_state", **payload})
                await asyncio.sleep(0.5)
        except WebSocketDisconnect:
            pass
        except Exception:  # noqa: BLE001 - client went away mid-send
            pass

    @app.websocket("/ws/quotes")
    async def quotes_ws(websocket: WebSocket):
        await websocket.accept()
        try:
            while True:
                await websocket.send_json({"type": "quotes", **service.quotes_snapshot()})
                await asyncio.sleep(0.5)
        except WebSocketDisconnect:
            pass
        except Exception:  # noqa: BLE001 - client went away mid-send
            pass

    return app
