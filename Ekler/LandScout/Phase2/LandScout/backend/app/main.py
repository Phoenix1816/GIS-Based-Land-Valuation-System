from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import database, errors, security
from .routers import listings, parcels
from .services.geometry import gis_versions


@asynccontextmanager
async def lifespan(app):
    database.init_db()
    yield


app = FastAPI(title="LandScout Backend", version="0.2.0", lifespan=lifespan,
              description="Kullanıcı tetiklemeli ilan analizi, parsel çözümleme ve onaylı kayıt. Yalnızca localhost.")

# Chrome: chrome-extension://<32 harf>  |  Firefox/Zen: moz-extension://<uuid>
# Uzantı kimliğinizi sabitlemek için: set LANDSCOUT_EXT_ID=<kimlik>
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=security.origin_regex().pattern,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type", "X-LandScout-Token"],
)
security.install(app)   # CORS'tan sonra eklenir -> dışta çalışır (Host/Origin/token denetimi)
errors.install(app)
app.include_router(listings.router)
app.include_router(parcels.router)


@app.get("/api/health")
def health():
    with database.connect() as con:
        n = con.execute("SELECT COUNT(*) FROM listings").fetchone()[0]
        ds = con.execute("SELECT COUNT(*) FROM parcel_datasets").fetchone()[0]
        pc = con.execute("SELECT COUNT(*) FROM parcels").fetchone()[0]
        uv = con.execute("PRAGMA user_version").fetchone()[0]
    return {"status": "ok", "version": app.version, "db_path": str(database.DB_PATH), "listing_count": n,
            "dataset_count": ds, "parcel_count": pc, "schema_version": uv, "gis": gis_versions()}
