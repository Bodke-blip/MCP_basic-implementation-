import httpx
from fastmcp import FastMCP


mcp = FastMCP("Weather MCP")

NWS_API_BASE = "https://api.weather.gov"
OPEN_METEO_GEOCODING_API = "https://geocoding-api.open-meteo.com/v1/search"
OPEN_METEO_FORECAST_API = "https://api.open-meteo.com/v1/forecast"
USER_AGENT = "weather-forecast-mcp/1.0"


async def make_nws_request(url: str) -> dict | None:
    """Fetch JSON from the National Weather Service API."""
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/geo+json",
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            return response.json()
        except Exception:
            return None


async def make_json_request(url: str, params: dict | None = None) -> dict | None:
    headers = {"User-Agent": USER_AGENT}
    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            response = await client.get(url, params=params, headers=headers)
            response.raise_for_status()
            return response.json()
        except Exception:
            return None


async def geocode_city(city: str) -> dict | None:
    data = await make_json_request(
        OPEN_METEO_GEOCODING_API,
        {
            "name": city,
            "count": 1,
            "language": "en",
            "format": "json",
        },
    )
    if not data or not data.get("results"):
        return None
    return data["results"][0]


async def fetch_current_weather(latitude: float, longitude: float) -> dict | None:
    return await make_json_request(
        OPEN_METEO_FORECAST_API,
        {
            "latitude": latitude,
            "longitude": longitude,
            "current": "temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,weather_code,wind_speed_10m",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            "forecast_days": 1,
            "timezone": "auto",
        },
    )


def format_city_name(location: dict) -> str:
    parts = [
        location.get("name"),
        location.get("admin1"),
        location.get("country"),
    ]
    return ", ".join(part for part in parts if part)


def weather_code_summary(code: int | None) -> str:
    summaries = {
        0: "Clear sky",
        1: "Mainly clear",
        2: "Partly cloudy",
        3: "Overcast",
        45: "Fog",
        48: "Depositing rime fog",
        51: "Light drizzle",
        53: "Moderate drizzle",
        55: "Dense drizzle",
        61: "Slight rain",
        63: "Moderate rain",
        65: "Heavy rain",
        71: "Slight snow",
        73: "Moderate snow",
        75: "Heavy snow",
        80: "Slight rain showers",
        81: "Moderate rain showers",
        82: "Violent rain showers",
        95: "Thunderstorm",
        96: "Thunderstorm with slight hail",
        99: "Thunderstorm with heavy hail",
    }
    return summaries.get(code, "Unknown conditions")


def format_alert(feature: dict) -> str:
    properties = feature["properties"]
    return "\n".join(
        [
            f"Event: {properties.get('event', 'Unknown')}",
            f"Area: {properties.get('areaDesc', 'Unknown')}",
            f"Severity: {properties.get('severity', 'Unknown')}",
            f"Description: {properties.get('description', 'No description available')}",
            f"Instructions: {properties.get('instruction', 'No specific instructions provided')}",
        ]
    )


@mcp.tool
async def get_alerts(state: str) -> str:
    """Get active weather alerts for a US state.

    Args:
        state: Two-letter US state code, for example CA, NY, or TX.
    """
    url = f"{NWS_API_BASE}/alerts/active/area/{state.upper()}"
    data = await make_nws_request(url)

    if not data or "features" not in data:
        return "Unable to fetch alerts or no alerts found."

    if not data["features"]:
        return "No active alerts for this state."

    alerts = [format_alert(feature) for feature in data["features"]]
    return "\n\n---\n\n".join(alerts)


@mcp.tool
async def get_forecast(latitude: float, longitude: float) -> str:
    """Get a weather forecast for a US location.

    Args:
        latitude: Latitude of the location.
        longitude: Longitude of the location.
    """
    points_url = f"{NWS_API_BASE}/points/{latitude},{longitude}"
    points_data = await make_nws_request(points_url)

    if not points_data:
        return "Unable to fetch forecast data for this location."

    forecast_url = points_data["properties"]["forecast"]
    forecast_data = await make_nws_request(forecast_url)

    if not forecast_data:
        return "Unable to fetch detailed forecast."

    periods = forecast_data["properties"]["periods"]
    forecasts = []
    for period in periods[:5]:
        forecasts.append(
            "\n".join(
                [
                    f"{period['name']}:",
                    f"Temperature: {period['temperature']} {period['temperatureUnit']}",
                    f"Wind: {period['windSpeed']} {period['windDirection']}",
                    f"Forecast: {period['detailedForecast']}",
                ]
            )
        )

    return "\n\n".join(forecasts)


@mcp.tool
async def get_city_weather(city: str) -> str:
    """Get current weather for a city by name.

    Args:
        city: City name, optionally with state or country, for example
            London, Mumbai, Paris France, or Austin Texas.
    """
    location = await geocode_city(city)
    if not location:
        return f"Could not find a matching city for '{city}'."

    weather = await fetch_current_weather(location["latitude"], location["longitude"])
    if not weather or "current" not in weather:
        return f"Could not fetch weather for {format_city_name(location)}."

    current = weather["current"]
    daily = weather.get("daily", {})
    return "\n".join(
        [
            f"Location: {format_city_name(location)}",
            f"Condition: {weather_code_summary(current.get('weather_code'))}",
            f"Temperature: {current.get('temperature_2m')} C",
            f"Feels like: {current.get('apparent_temperature')} C",
            f"Humidity: {current.get('relative_humidity_2m')}%",
            f"Wind speed: {current.get('wind_speed_10m')} km/h",
            f"Precipitation now: {current.get('precipitation')} mm",
            f"Today's high: {daily.get('temperature_2m_max', ['Unknown'])[0]} C",
            f"Today's low: {daily.get('temperature_2m_min', ['Unknown'])[0]} C",
            f"Today's max precipitation chance: {daily.get('precipitation_probability_max', ['Unknown'])[0]}%",
        ]
    )


@mcp.tool
async def compare_city_weather(cities: list[str]) -> str:
    """Compare current weather across multiple cities.

    Args:
        cities: A list of city names to compare, for example
            ["Mumbai", "London", "New York"].
    """
    if len(cities) < 2:
        return "Please provide at least two cities to compare."

    rows = []
    for city in cities:
        location = await geocode_city(city)
        if not location:
            rows.append(f"{city}: city not found")
            continue

        weather = await fetch_current_weather(location["latitude"], location["longitude"])
        if not weather or "current" not in weather:
            rows.append(f"{format_city_name(location)}: weather unavailable")
            continue

        current = weather["current"]
        daily = weather.get("daily", {})
        rows.append(
            " | ".join(
                [
                    format_city_name(location),
                    f"{weather_code_summary(current.get('weather_code'))}",
                    f"temp {current.get('temperature_2m')} C",
                    f"feels {current.get('apparent_temperature')} C",
                    f"humidity {current.get('relative_humidity_2m')}%",
                    f"wind {current.get('wind_speed_10m')} km/h",
                    f"high/low {daily.get('temperature_2m_max', ['?'])[0]}/{daily.get('temperature_2m_min', ['?'])[0]} C",
                    f"rain chance {daily.get('precipitation_probability_max', ['?'])[0]}%",
                ]
            )
        )

    return "\n".join(rows)


if __name__ == "__main__":
    mcp.run()
