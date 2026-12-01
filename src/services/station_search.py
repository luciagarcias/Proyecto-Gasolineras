import math
import sqlite3
from pathlib import Path

DB_PATH = Path("data/fuel_stations.db")

VALID_FUELS = {
    "gasoline_95": "price_gasoline_95",
    "gasoline_98": "price_gasoline_98",
    "diesel_a": "price_diesel_a",
    "diesel_premium": "price_diesel_premium",
}

# Velocidad media en carretera/acceso a área de servicio (~80 km/h -> 0.75 min/km)
ROAD_MINUTES_PER_KM = 0.75


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calcula la distancia en kilómetros entre dos coordenadas GPS."""
    earth_radius_km = 6371.0

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(delta_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return round(earth_radius_km * c, 2)


def recommend_best_stations(
    lat: float,
    lon: float,
    dest_lat: float | None = None,
    dest_lon: float | None = None,
    fuel: str = "gasoline_95",
    liters: float = 40.0,
    consumption_l_100km: float = 6.5,
    max_km: float = 15.0,
    max_detour_km: float | None = 5.0,
    max_detour_minutes: float | None = 10.0,
    max_minutes: float | None = None,
    limit: int = 5,
    db_path: Path = DB_PATH,
) -> list[dict]:
    """
    Recomienda las gasolineras más rentables:
    - Modo Normal (sin destino): máximo `max_km` Y (si se indica) `max_minutes`
      hasta la gasolinera.
    - Modo Viaje (con destino): filtra por `max_detour_km` Y `max_detour_minutes`.
    """
    if fuel not in VALID_FUELS:
        raise ValueError(f"Combustible no válido. Elige entre: {list(VALID_FUELS.keys())}")

    price_col = VALID_FUELS[fuel]
    has_destination = dest_lat is not None and dest_lon is not None

    # Calculamos el tope efectivo de desvío combinando km y minutos si ambos existen
    detour_limits = []
    if max_detour_km is not None:
        detour_limits.append(max_detour_km)
    if max_detour_minutes is not None:
        detour_limits.append(max_detour_minutes / ROAD_MINUTES_PER_KM)
    effective_max_detour_km = min(detour_limits) if detour_limits else 10.0

    # Radio efectivo en modo normal: el más restrictivo entre km y minutos
    effective_max_km = max_km
    if max_minutes is not None:
        effective_max_km = min(max_km, max_minutes / ROAD_MINUTES_PER_KM)

    # 1. Definimos el rectángulo de búsqueda en SQL
    if has_destination:
        margin = effective_max_detour_km / 111.0
        min_lat = min(lat, dest_lat) - margin
        max_lat = max(lat, dest_lat) + margin
        min_lon = min(lon, dest_lon) - margin
        max_lon = max(lon, dest_lon) + margin
        direct_distance = haversine_km(lat, lon, dest_lat, dest_lon)
    else:
        lat_margin = effective_max_km / 111.0
        lon_margin = effective_max_km / (111.0 * math.cos(math.radians(lat)))
        min_lat, max_lat = lat - lat_margin, lat + lat_margin
        min_lon, max_lon = lon - lon_margin, lon + lon_margin
        direct_distance = 0.0

    query = f"""
        SELECT
            station_id, brand, address, municipality, schedule,
            latitude, longitude, {price_col} AS price
        FROM fuel_stations
        WHERE {price_col} IS NOT NULL
          AND latitude BETWEEN ? AND ?
          AND longitude BETWEEN ? AND ?
    """

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(query, (min_lat, max_lat, min_lon, max_lon)).fetchall()

    # 2. Filtramos y calculamos coste total, km extra y minutos extra
    results = []
    for row in rows:
        dist_from_origin = haversine_km(lat, lon, row["latitude"], row["longitude"])

        if has_destination:
            dist_to_dest = haversine_km(row["latitude"], row["longitude"], dest_lat, dest_lon)
            extra_km = max(0.0, round(dist_from_origin + dist_to_dest - direct_distance, 2))
            if extra_km > effective_max_detour_km:
                continue
        else:
            if dist_from_origin > effective_max_km:
                continue
            extra_km = dist_from_origin

        extra_minutes = round(extra_km * ROAD_MINUTES_PER_KM, 1)
        price = row["price"]
        fuel_cost = liters * price
        trip_cost = (extra_km / 100.0) * consumption_l_100km * price
        total_cost = fuel_cost + trip_cost

        station = dict(row)
        station["distance_km"] = dist_from_origin
        station["extra_km"] = extra_km
        station["extra_minutes"] = extra_minutes
        station["fuel_cost"] = round(fuel_cost, 2)
        station["trip_cost"] = round(trip_cost, 2)
        station["total_cost"] = round(total_cost, 2)
        results.append(station)

    # 3. Ordenamos por el coste total real más bajo
    results.sort(key=lambda s: s["total_cost"])
    return results[:limit]


if __name__ == "__main__":
    print("=== MODO 1: NORMAL (Hasta 15 km desde Puerta del Sol) ===")
    normales = recommend_best_stations(lat=40.4168, lon=-3.7038, max_km=15.0, limit=3)
    for st in normales:
        print(
            f"Total: {st['total_cost']} € (Surtidor: {st['fuel_cost']} € + Ida: {st['trip_cost']} €) | "
            f"{st['price']} €/L a {st['distance_km']} km (~{st['extra_minutes']} min) -> "
            f"{st['brand']} | {st['address']} ({st['municipality']})"
        )

    print("\n=== MODO 2: VIAJE (Madrid -> Valencia, máx 5 km / 10 min de desvío) ===")
    en_ruta = recommend_best_stations(
        lat=40.4168, lon=-3.7038,
        dest_lat=39.4699, dest_lon=-0.3763,
        max_detour_km=5.0,
        max_detour_minutes=10.0,
        limit=3,
    )
    for st in en_ruta:
        print(
            f"Total: {st['total_cost']} € (Surtidor: {st['fuel_cost']} € + Desvío: {st['trip_cost']} €) | "
            f"{st['price']} €/L | Desvío: +{st['extra_km']} km (~{st['extra_minutes']} min) -> "
            f"{st['brand']} | {st['address']} ({st['municipality']})"
        )