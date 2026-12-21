import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from . import database

@asynccontextmanager
async def lifespan(app):
    database.init_db()
    yield

app = FastAPI(title="LandScout Backend", version="0.1.0", lifespan=lifespan)

# Chrome: chrome-extension://<32 harf>  |  Firefox/Zen: moz-extension://<uuid>
ext_id = os.environ.get("LANDSCOUT_EXT_ID", "[a-p]{32}")
moz_id = os.environ.get("LANDSCOUT_MOZ_ID", "[0-9a-f-]{36}")
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=rf"^(chrome-extension://{ext_id}|moz-extension://{moz_id})$",
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-LandScout-Token"],
)

@app.get("/api/health")
def health():
    with database.connect() as con:
        n = con.execute("SELECT COUNT(*) FROM listings").fetchone()[0]
    return {"status": "ok", "version": app.version, "db_path": str(database.DB_PATH), "listing_count": n}
