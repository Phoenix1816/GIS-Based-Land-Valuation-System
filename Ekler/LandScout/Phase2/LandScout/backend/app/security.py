"""Yerel güvenlik: Host/Origin denetimi (DNS-rebinding ve CSRF), isteğe bağlı paylaşımlı belirteç, yükleme sınırı."""
from __future__ import annotations

import os
import re

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

ALLOWED_HOSTS = {"127.0.0.1", "localhost", "[::1]", "testserver"}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
MAX_UPLOAD_BYTES = int(os.environ.get("LANDSCOUT_MAX_UPLOAD_MB", "100")) * 1024 * 1024


def origin_regex() -> re.Pattern:
    ext_id = os.environ.get("LANDSCOUT_EXT_ID", "[a-p]{32}")
    moz_id = os.environ.get("LANDSCOUT_MOZ_ID", "[0-9a-f-]{36}")
    return re.compile(rf"^(chrome-extension://{ext_id}|moz-extension://{moz_id})$")


def install(app: FastAPI) -> None:
    pattern = origin_regex()
    token = os.environ.get("LANDSCOUT_TOKEN")

    def deny(code: str, msg: str, status: int):
        return JSONResponse({"error": {"code": code, "message": msg, "details": None}}, status_code=status)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        h = request.headers.get("host") or ""
        host = h[: h.index("]") + 1] if h.startswith("[") and "]" in h else h.split(":")[0]
        if host not in ALLOWED_HOSTS:
            return deny("BAD_HOST", "Yalnızca localhost/127.0.0.1 üzerinden erişilebilir.", 403)
        if request.method != "OPTIONS":
            origin = request.headers.get("origin")
            if request.method not in SAFE_METHODS and origin and not pattern.match(origin):
                return deny("BAD_ORIGIN", "Bu kaynaktan yazma isteğine izin verilmiyor.", 403)
            if token and request.url.path.startswith("/api/") and request.headers.get("x-landscout-token") != token:
                return deny("BAD_TOKEN", "Geçersiz veya eksik X-LandScout-Token.", 401)
        return await call_next(request)
