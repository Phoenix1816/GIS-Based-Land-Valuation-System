"""Yapılandırılmış hata yanıtları: {"error": {"code", "message", "details"}}"""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .services.geometry import GISError, GISUnavailable
from .services.listing_store import SaveError


def _body(code: str, message: str, details=None) -> dict:
    return {"error": {"code": code, "message": message, "details": details}}


def install(app: FastAPI) -> None:
    @app.exception_handler(GISError)
    async def _gis(_: Request, exc: GISError):
        return JSONResponse(_body(exc.code, exc.message, exc.details), status_code=exc.status_code)

    @app.exception_handler(GISUnavailable)
    async def _gis_missing(_: Request, exc: GISUnavailable):
        return JSONResponse(_body("GIS_UNAVAILABLE", str(exc)), status_code=503)

    @app.exception_handler(SaveError)
    async def _save(_: Request, exc: SaveError):
        return JSONResponse(_body(exc.code, exc.message, exc.details), status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        details = [{"loc": [str(x) for x in e.get("loc", [])], "message": e.get("msg"), "type": e.get("type")}
                   for e in exc.errors()]
        return JSONResponse(_body("VALIDATION_ERROR", "İstek doğrulanamadı.", details), status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException):
        return JSONResponse(_body(f"HTTP_{exc.status_code}", str(exc.detail)), status_code=exc.status_code)
