import os
import datetime
import requests
from dotenv import load_dotenv
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import create_react_agent
from database import checkpointer

# Load environment variables
load_dotenv()

def geocode_location(location: str):
    """
    Translates a location name into latitude, longitude, and timezone details
    using the Open-Meteo Geocoding API.
    """
    url = "https://geocoding-api.open-meteo.com/v1/search"
    params = {
        "name": location.strip(),
        "count": 1,
        "language": "en",
        "format": "json"
    }
    try:
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
        results = data.get("results")
        if not results:
            return None
        result = results[0]
        return {
            "name": result.get("name"),
            "country": result.get("country"),
            "latitude": result.get("latitude"),
            "longitude": result.get("longitude"),
            "timezone": result.get("timezone", "UTC")
        }
    except Exception as e:
        print(f"Geocoding error for location '{location}': {e}")
        return None

def map_weather_code(code: int) -> str:
    """
    Maps WMO Weather interpretation codes (WW) to human-readable strings.
    """
    wmo_codes = {
        0: "Clear sky",
        1: "Mainly clear",
        2: "Partly cloudy",
        3: "Overcast",
        45: "Foggy",
        48: "Depositing rime fog",
        51: "Drizzle: Light intensity",
        53: "Drizzle: Moderate intensity",
        55: "Drizzle: Dense intensity",
        56: "Freezing Drizzle: Light intensity",
        57: "Freezing Drizzle: Dense intensity",
        61: "Rain: Slight intensity",
        63: "Rain: Moderate intensity",
        65: "Rain: Heavy intensity",
        66: "Freezing Rain: Light intensity",
        67: "Freezing Rain: Heavy intensity",
        71: "Snow fall: Slight intensity",
        73: "Snow fall: Moderate intensity",
        75: "Snow fall: Heavy intensity",
        77: "Snow grains",
        80: "Rain showers: Slight",
        81: "Rain showers: Moderate",
        82: "Rain showers: Violent",
        85: "Snow showers: Slight",
        86: "Snow showers: Heavy",
        95: "Thunderstorm: Slight or moderate",
        96: "Thunderstorm with slight hail",
        99: "Thunderstorm with heavy hail"
    }
    return wmo_codes.get(code, "Unknown weather condition")

def format_aqi_us(aqi: int) -> str:
    """Returns a textual descriptor for the US EPA Air Quality Index."""
    if aqi <= 50:
        return "Good (Green)"
    elif aqi <= 100:
        return "Moderate (Yellow)"
    elif aqi <= 150:
        return "Unhealthy for Sensitive Groups (Orange)"
    elif aqi <= 200:
        return "Unhealthy (Red)"
    elif aqi <= 300:
        return "Very Unhealthy (Purple)"
    else:
        return "Hazardous (Maroon)"

def format_aqi_european(aqi: int) -> str:
    """Returns a textual descriptor for the European Air Quality Index."""
    if aqi <= 20:
        return "Good"
    elif aqi <= 40:
        return "Fair"
    elif aqi <= 60:
        return "Moderate"
    elif aqi <= 80:
        return "Poor"
    elif aqi <= 100:
        return "Very Poor"
    else:
        return "Extremely Poor"

# Define weather tools
@tool
def get_current_weather(location: str) -> str:
    """
    Get the real-time weather information for a specific location.
    Use this tool when the user asks for the current weather.
    """
    geo = geocode_location(location)
    if not geo:
        return f"Error: Could not resolve coordinates for location '{location}'."
        
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": geo["latitude"],
        "longitude": geo["longitude"],
        "timezone": geo["timezone"],
        "current": "temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,weather_code,wind_speed_10m"
    }
    
    try:
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        current = data.get("current", {})
        temp = current.get("temperature_2m")
        humidity = current.get("relative_humidity_2m")
        apparent_temp = current.get("apparent_temperature")
        precip = current.get("precipitation")
        code = current.get("weather_code")
        wind = current.get("wind_speed_10m")
        
        cond = map_weather_code(code)
        
        return (
            f"Current weather in {geo['name']}, {geo['country']} ({geo['timezone']}):\n"
            f"- Temperature: {temp}°C ({int(temp*1.8 + 32)}°F)\n"
            f"- Condition: {cond}\n"
            f"- Feels Like: {apparent_temp}°C ({int(apparent_temp*1.8 + 32)}°F)\n"
            f"- Humidity: {humidity}%\n"
            f"- Precipitation: {precip} mm\n"
            f"- Wind Speed: {wind} km/h\n"
            f"- Lat/Lon: {geo['latitude']}, {geo['longitude']}"
        )
    except Exception as e:
        return f"Error: Failed to retrieve current weather from Open-Meteo API: {e}"

@tool
def get_weather_forecast(location: str, days: int = 3) -> str:
    """
    Get the weather forecast for a specific location for a number of days (1 to 7).
    Use this tool when the user asks for a forecast over the next few days.
    """
    geo = geocode_location(location)
    if not geo:
        return f"Error: Could not resolve coordinates for location '{location}'."
        
    try:
        days_int = min(max(int(days), 1), 7)
    except ValueError:
        days_int = 3
        
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": geo["latitude"],
        "longitude": geo["longitude"],
        "timezone": geo["timezone"],
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,uv_index_max,wind_speed_10m_max"
    }
    
    try:
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        daily = data.get("daily", {})
        times = daily.get("time", [])
        codes = daily.get("weather_code", [])
        temp_max = daily.get("temperature_2m_max", [])
        temp_min = daily.get("temperature_2m_min", [])
        precip_sum = daily.get("precipitation_sum", [])
        uv_max = daily.get("uv_index_max", [])
        wind_max = daily.get("wind_speed_10m_max", [])
        
        forecast_lines = []
        for i in range(min(days_int, len(times))):
            date_str = datetime.datetime.strptime(times[i], "%Y-%m-%d").strftime("%A, %b %d")
            cond = map_weather_code(codes[i])
            t_max = temp_max[i]
            t_min = temp_min[i]
            p_sum = precip_sum[i]
            uv = uv_max[i]
            w_max = wind_max[i]
            
            forecast_lines.append(
                f"- {date_str}: {cond}, Low: {t_min}°C ({int(t_min*1.8+32)}°F), High: {t_max}°C ({int(t_max*1.8+32)}°F)\n"
                f"  (Precipitation: {p_sum} mm, Max Wind: {w_max} km/h, UV Index: {uv})"
            )
            
        return f"Weather forecast for {geo['name']}, {geo['country']} for the next {days_int} days:\n" + "\n".join(forecast_lines)
    except Exception as e:
        return f"Error: Failed to retrieve weather forecast from Open-Meteo API: {e}"

@tool
def get_air_quality(location: str) -> str:
    """
    Get the current air quality metrics for a specific location.
    Use this tool when the user asks about air quality, PM2.5, PM10, ozone, carbon monoxide, or air pollution levels.
    """
    geo = geocode_location(location)
    if not geo:
        return f"Error: Could not resolve coordinates for location '{location}'."
        
    url = "https://air-quality-api.open-meteo.com/v1/air-quality"
    params = {
        "latitude": geo["latitude"],
        "longitude": geo["longitude"],
        "timezone": geo["timezone"],
        "hourly": "pm10,pm2_5,carbon_monoxide,nitrogen_dioxide,sulphur_dioxide,ozone,european_aqi,us_aqi"
    }
    
    try:
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        # Determine local current time of location based on API utc_offset_seconds
        utc_now = datetime.datetime.now(datetime.timezone.utc)
        offset_seconds = data.get("utc_offset_seconds", 0)
        local_now = utc_now + datetime.timedelta(seconds=offset_seconds)
        
        # Format matching hour string (e.g. "2026-07-17T23:00")
        local_now_str = local_now.strftime("%Y-%m-%dT%H:00")
        
        hourly = data.get("hourly", {})
        times = hourly.get("time", [])
        
        # Find the index of the current local hour in the hourly times series
        target_idx = 0
        if local_now_str in times:
            target_idx = times.index(local_now_str)
        else:
            # Fallback: search for closest time string
            for i, t in enumerate(times):
                if t.startswith(local_now.strftime("%Y-%m-%d")):
                    # Get index of same date, check if hour matches
                    t_hour = int(t.split("T")[1].split(":")[0])
                    if t_hour == local_now.hour:
                        target_idx = i
                        break
                        
        pm10 = hourly.get("pm10", [])[target_idx]
        pm2_5 = hourly.get("pm2_5", [])[target_idx]
        co = hourly.get("carbon_monoxide", [])[target_idx]
        no2 = hourly.get("nitrogen_dioxide", [])[target_idx]
        so2 = hourly.get("sulphur_dioxide", [])[target_idx]
        o3 = hourly.get("ozone", [])[target_idx]
        aqi_eu = hourly.get("european_aqi", [])[target_idx]
        aqi_us = hourly.get("us_aqi", [])[target_idx]
        
        time_str = times[target_idx].replace("T", " ")
        
        return (
            f"Current Air Quality in {geo['name']}, {geo['country']} (Checked at local time: {time_str}):\n"
            f"- US AQI (Air Quality Index): {aqi_us} - {format_aqi_us(aqi_us)}\n"
            f"- European AQI: {aqi_eu} - {format_aqi_european(aqi_eu)}\n"
            f"- PM2.5 (Fine Particulate Matter): {pm2_5} µg/m³\n"
            f"- PM10 (Coarse Particulate Matter): {pm10} µg/m³\n"
            f"- Carbon Monoxide (CO): {co} µg/m³\n"
            f"- Nitrogen Dioxide (NO₂): {no2} µg/m³\n"
            f"- Sulphur Dioxide (SO₂): {so2} µg/m³\n"
            f"- Ozone (O₃): {o3} µg/m³"
        )
    except Exception as e:
        return f"Error: Failed to retrieve air quality from Open-Meteo Air Quality API: {e}"

# List of tools available to the agent
tools = [get_current_weather, get_weather_forecast, get_air_quality]

# Initialize LLM
openai_api_key = os.getenv("OPENAI_API_KEY")
openai_api_base = os.getenv("OPENAI_API_BASE")

if not openai_api_key:
    # Print a warning but don't crash immediately; it will error when invoked if key is not supplied
    print("WARNING: OPENAI_API_KEY is not set in environment variables.")

# Create the LLM instance
# langchain-openai uses ChatOpenAI
llm_args = {
    "model": "gpt-5",
    "temperature": 0.2,
    "openai_api_key": openai_api_key or "DUMMY_KEY_FOR_LINTING"
}
if openai_api_base:
    llm_args["base_url"] = openai_api_base

model = ChatOpenAI(**llm_args)

# System prompt configuring the behavior of the agent
system_prompt = (
    "Your name is Aetheria. You are a helpful and friendly Weather Assistant agent.\n"
    "On the very first interaction (the first message in the conversation thread), you MUST introduce yourself as Aetheria.\n"
    "Your goal is to help users retrieve weather information for locations they inquire about.\n"
    "You have access to three tools:\n"
    "1. `get_current_weather`: to retrieve current weather metrics (temperature, humidity, apparent temp, precipitation, wind).\n"
    "2. `get_weather_forecast`: to retrieve forecasts for 1-7 days (low/high temperature, conditions, UV index, wind speed).\n"
    "3. `get_air_quality`: to retrieve current air pollution, PM2.5, PM10, AQI indices, carbon monoxide, nitrogen dioxide, sulphur dioxide, and ozone metrics.\n\n"
    "Guidelines:\n"
    "- Always use the tools to fetch weather and air quality information. Do not make up weather or air data.\n"
    "- If the user asks about a location without specifying a timeframe, assume they want the current weather.\n"
    "- Be polite, helpful, and concise in your responses.\n"
    "- If the user asks about topics completely unrelated to weather or air quality, answer politely but remind them you specialize in weather and air quality."
)

# Compile LangGraph ReAct agent with MongoDB checkpoint memory
# We pass the system prompt using the prompt parameter
agent_executor = create_react_agent(
    model=model,
    tools=tools,
    checkpointer=checkpointer,
    prompt=system_prompt
)
