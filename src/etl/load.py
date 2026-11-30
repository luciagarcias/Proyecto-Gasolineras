import sqlite3
from pathlib import Path
import pandas as pd

from src.etl.extract import fetch_fuel_stations
from src.etl.transform import clean_fuel_data

DB_PATH = Path("data/fuel_stations.db")


def init_db(conn: sqlite3.Connection) -> None:
    """Crea la tabla fuel_stations y sus índices si aún no existen."""
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS fuel_stations (
            station_id INTEGER PRIMARY KEY,
            brand TEXT,
            address TEXT,
            locality TEXT,
            municipality TEXT,
            province TEXT,
            postal_code TEXT,
            schedule TEXT,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            price_gasoline_95 REAL,
            price_gasoline_98 REAL,
            price_diesel_a REAL,
            price_diesel_premium REAL,
            updated_at TEXT
        )
    """)
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_municipality ON fuel_stations (municipality)"
    )
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_coords ON fuel_stations (latitude, longitude)"
    )
    conn.commit()


def load_fuel_data(df: pd.DataFrame, db_path: Path = DB_PATH) -> int:
    """
    Inserta o actualiza los registros del DataFrame limpio en SQLite.
    Devuelve el número de filas procesadas.
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)

    # Convertimos NaN de pandas a None para que SQLite los guarde como NULL reales
    df_sql = df.where(pd.notnull(df), None) # (mantiene los valores donde la condición es True (verdadera) y reemplaza con None donde la condición es False (falsa).)

    columns = [
        "station_id",
        "brand",
        "address",
        "locality",
        "municipality",
        "province",
        "postal_code",
        "schedule",
        "latitude",
        "longitude",
        "price_gasoline_95",
        "price_gasoline_98",
        "price_diesel_a",
        "price_diesel_premium",
        "updated_at",
    ]
    records = df_sql[columns].to_records(index=False).tolist() # Ordena 15 columnas y convierte a lista.

    upsert_sql = f"""
        INSERT INTO fuel_stations ({", ".join(columns)})
        VALUES ({", ".join(["?"] * len(columns))})
        ON CONFLICT(station_id) DO UPDATE SET
            brand = excluded.brand,
            address = excluded.address,
            locality = excluded.locality,
            municipality = excluded.municipality,
            province = excluded.province,
            postal_code = excluded.postal_code,
            schedule = excluded.schedule,
            latitude = excluded.latitude,
            longitude = excluded.longitude,
            price_gasoline_95 = excluded.price_gasoline_95,
            price_gasoline_98 = excluded.price_gasoline_98,
            price_diesel_a = excluded.price_diesel_a,
            price_diesel_premium = excluded.price_diesel_premium,
            updated_at = excluded.updated_at
    """

    with sqlite3.connect(db_path) as conn:
        init_db(conn)
        cursor = conn.cursor()
        cursor.executemany(upsert_sql, records)
        conn.commit()

    return len(records)


if __name__ == "__main__":
    fecha, raw_data = fetch_fuel_stations()
    df_clean = clean_fuel_data(fecha, raw_data)
    total_saved = load_fuel_data(df_clean)

    print(f"Carga completada en '{DB_PATH}': {total_saved} gasolineras guardadas/actualizadas.")

    # Verificación rápida con una consulta SQL real
    with sqlite3.connect(DB_PATH) as conn:
        query = """
            SELECT brand, municipality, address, price_gasoline_95
            FROM fuel_stations
            WHERE municipality = 'Madrid' AND price_gasoline_95 IS NOT NULL
            ORDER BY price_gasoline_95 ASC
            LIMIT 5
        """
        top_madrid = pd.read_sql_query(query, conn)
        print("\n--- Top 5 Gasolina 95 más barata en Madrid ---")
        print(top_madrid.to_string(index=False))