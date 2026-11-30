import pandas as pd
from src.etl.extract import fetch_fuel_stations

COLUMN_MAPPING = {
    "IDEESS": "station_id",
    "Rótulo": "brand",
    "Dirección": "address",
    "Localidad": "locality",
    "Municipio": "municipality",
    "Provincia": "province",
    "C.P.": "postal_code",
    "Horario": "schedule",
    "Latitud": "latitude",
    "Longitud (WGS84)": "longitude",
    "Precio Gasolina 95 E5": "price_gasoline_95",
    "Precio Gasolina 98 E5": "price_gasoline_98",
    "Precio Gasoleo A": "price_diesel_a",
    "Precio Gasoleo Premium": "price_diesel_premium",
}

NUMERIC_COLS = [
    "latitude",
    "longitude",
    "price_gasoline_95",
    "price_gasoline_98",
    "price_diesel_a",
    "price_diesel_premium",
]


def clean_fuel_data(fecha_actualizacion: str, raw_stations: list[dict]) -> pd.DataFrame:
    """Limpia y normaliza los registros en bruto de la API del Ministerio."""
    df = pd.DataFrame(raw_stations)

    # 1. Filtrar y renombrar columnas
    df = df[list(COLUMN_MAPPING.keys())].rename(columns=COLUMN_MAPPING)

    # 2. Normalizar campos de texto
    text_cols = ["brand", "address", "locality", "municipality", "province", "schedule"]
    for col in text_cols:
        df[col] = df[col].astype(str).str.strip()

    df["brand"] = df["brand"].str.upper()

    # 3. Convertir precios y coordenadas a formato numérico (float)
    for col in NUMERIC_COLS:
        df[col] = (
            df[col]
            .astype(str)
            .str.replace(",", ".", regex=False)
            .str.strip()
        )
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # 4. Eliminar registros sin ubicación o sin ningún precio
    df = df.dropna(subset=["station_id", "latitude", "longitude"])
    price_cols = [
        "price_gasoline_95",
        "price_gasoline_98",
        "price_diesel_a",
        "price_diesel_premium",
    ]
    df = df.dropna(subset=price_cols, how="all")

    # 5. Añadir trazabilidad y tipado final
    df["updated_at"] = fecha_actualizacion
    df["station_id"] = df["station_id"].astype(int)

    return df.reset_index(drop=True)


if __name__ == "__main__":
    fecha, raw_data = fetch_fuel_stations()
    df_clean = clean_fuel_data(fecha, raw_data)

    print(f"Total de gasolineras válidas tras limpieza: {len(df_clean)}")
    print("\n--- Tipos de datos ---")
    print(df_clean.dtypes)
    print("\n--- Muestra de registros limpios ---")
    print(
        df_clean[
            ["station_id", "brand", "municipality", "latitude", "longitude", "price_gasoline_95", "price_diesel_a"]
        ].head(5)
    )