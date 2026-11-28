import requests
import pandas as pd

# Endpoint oficial de precios de carburantes en estaciones terrestres (España)
API_URL = (
    "https://sedeaplicaciones.minetur.gob.es/"
    "ServiciosRESTCarburantes/PreciosCarburantes/EstacionesTerrestres/"
)


def fetch_fuel_stations() -> tuple[str, list[dict]]:
    """
    Descarga los datos en bruto de todas las gasolineras de España desde la API
    del Ministerio y devuelve la fecha de actualización junto con la lista de registros.
    """
    headers = {
        "Accept": "application/json",
        "User-Agent": "Mozilla/5.0 (FuelRouteOptimizer/1.0)",
    }

    print("Conectando con la API del Ministerio...")
    response = requests.get(API_URL, headers=headers, timeout=30)
    response.raise_for_status()  # Lanza error si la respuesta HTTP no es 200 OK

    data = response.json()
    fecha_actualizacion = data.get("Fecha", "Desconocida")
    lista_estaciones = data.get("ListaEESSPrecio", [])

    return fecha_actualizacion, lista_estaciones


if __name__ == "__main__":


    fecha, estaciones = fetch_fuel_stations()

    print(f"Conexión exitosa. Fecha de datos del Ministerio: {fecha}")
    print(f"Total de gasolineras descargadas: {len(estaciones)}")

    # Convertimos a DataFrame para inspeccionar columnas y una muestra real
    df_raw = pd.DataFrame(estaciones)
    print("\n--- Columnas disponibles en la API ---")
    print(list(df_raw.columns))

    print("\n--- Ejemplo de los primeros 3 registros (campos clave) ---")
    columnas_interes = [
        "IDEESS",
        "Rótulo",
        "Municipio",
        "Provincia",
        "Latitud",
        "Longitud (WGS84)",
        "Precio Gasolina 95 E5",
        "Precio Gasoleo A",
    ]
    # Filtramos solo las columnas que existan por seguridad
    cols_presentes = [c for c in columnas_interes if c in df_raw.columns]
    print(df_raw[cols_presentes].head(3).to_string(index=False))