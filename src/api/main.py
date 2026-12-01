import asyncio
import os
import sqlite3
import time
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from src.etl.extract import fetch_fuel_stations
from src.etl.load import load_fuel_data
from src.etl.transform import clean_fuel_data
from src.services.station_search import DB_PATH, VALID_FUELS, recommend_best_stations

UPDATE_INTERVAL_SECONDS = 30 * 60  # 30 minutos


def run_etl_pipeline() -> int: 
    """Ejecuta el pipeline completo: Extract -> Transform -> Load."""
    fecha, raw_data = fetch_fuel_stations()
    df_clean = clean_fuel_data(fecha, raw_data)
    return load_fuel_data(df_clean)


def is_db_stale(db_path: Path = DB_PATH) -> bool:
    """Devuelve True si la BD no existe o tiene más de 30 minutos."""
    if not db_path.exists():
        return True
    age_seconds = time.time() - os.path.getmtime(db_path)
    return age_seconds >= UPDATE_INTERVAL_SECONDS


async def auto_update_loop() -> None:
    """Bucle en segundo plano que actualiza los datos cada 30 minutos."""
    while True:
        if is_db_stale():
            try:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] Actualizando precios del Ministerio...")
                total = await asyncio.to_thread(run_etl_pipeline)
                print(f"[{datetime.now().strftime('%H:%M:%S')}] Base de datos actualizada ({total} gasolineras).")
            except Exception as e:
                print(f"[ERROR ETL] No se pudieron actualizar los datos: {e}")
        await asyncio.sleep(60)  # Comprueba cada minuto si ya pasaron 30 min


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(auto_update_loop())
    yield
    task.cancel()


app = FastAPI(title="Buscador de Gasolineras Rentables", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
def read_index():
    return FileResponse("static/index.html")


@app.get("/api/status")
def get_db_status():
    """Devuelve la fecha oficial de los precios del Ministerio guardada en SQLite."""
    if not DB_PATH.exists():
        return {"updated_at": "Sin datos aún"}
    try:
        with sqlite3.connect(DB_PATH) as conn:
            row = conn.execute("SELECT updated_at FROM fuel_stations LIMIT 1").fetchone()
            if row and row[0]:
                return {"updated_at": row[0]}
    except Exception:
        pass
    mtime = datetime.fromtimestamp(os.path.getmtime(DB_PATH))
    return {"updated_at": mtime.strftime("%d/%m/%Y %H:%M")}


@app.get("/api/recommend")
def get_recommendations(
    lat: float = Query(..., description="Latitud de origen"),
    lon: float = Query(..., description="Longitud de origen"),
    dest_lat: float | None = Query(None, description="Latitud de destino (opcional)"),
    dest_lon: float | None = Query(None, description="Longitud de destino (opcional)"),
    fuel: str = Query("gasoline_95", description="Tipo de combustible"),
    liters: float = Query(40.0, gt=0, le=150, description="Litros a repostar"),
    consumption: float = Query(6.5, gt=0, le=30, description="Consumo medio L/100km"),
    max_km: float = Query(15.0, gt=0, le=100, description="Radio máximo en modo normal"),
    max_minutes: float | None = Query(None, gt=0, le=120, description="Tiempo máximo hasta la gasolinera en modo normal (min)"),
    max_detour_km: float | None = Query(5.0, gt=0, le=50, description="Desvío máximo en km"),
    max_detour_minutes: float | None = Query(10.0, gt=0, le=60, description="Desvío máximo en min"),
    limit: int = Query(5, ge=1, le=20),
):
    if fuel not in VALID_FUELS:
        raise HTTPException(status_code=400, detail="Combustible no válido.")

    results = recommend_best_stations(
        lat=lat,
        lon=lon,
        dest_lat=dest_lat,
        dest_lon=dest_lon,
        fuel=fuel,
        liters=liters,
        consumption_l_100km=consumption,
        max_km=max_km,
        max_minutes=max_minutes,
        max_detour_km=max_detour_km,
        max_detour_minutes=max_detour_minutes,
        limit=limit,
    )
    return {"count": len(results), "stations": results}