# Aetheria — Weather Agent Backend

FastAPI backend for **Aetheria**, a conversational AI weather and air quality assistant powered by **LangChain**, **LangGraph** (ReAct agent), **Open-Meteo** live APIs, and **MongoDB Atlas** state persistence.

## Features

- **LangGraph ReAct Agent (`agent.py`)**: Autonomous reasoning-and-action loop using `ChatOpenAI` (`gpt-5` via OpenAI or OpenAI-compatible `OPENAI_API_BASE`).
- **Live Open-Meteo Tools**:
  - `get_current_weather`: Geocodes a city name and fetches current temperature (°C/°F), apparent temperature, humidity, precipitation, wind speed, and WMO weather condition.
  - `get_weather_forecast`: Retrieves 1–7 day daily forecasts including min/max temperatures, weather conditions, precipitation sum, max wind speed, and max UV index.
  - `get_air_quality`: Queries hourly air quality metrics matched to the target city's local hour (`utc_offset_seconds`), returning US AQI, European AQI, PM2.5, PM10, CO, NO₂, SO₂, and O₃.
- **Persistent Conversation Memory (`database.py`)**:
  - Uses `MongoDBSaver` from `langgraph-checkpoint-mongodb` to persist conversation checkpoints per `thread_id` and stores session metadata in MongoDB (`chat_sessions`).
  - Automatic reconnection and graceful fallback to LangGraph `MemorySaver` + in-memory session storage if MongoDB is unreachable.
- **REST API (`main.py`)**: Full session management and chat endpoints with CORS enabled.

## Prerequisites

- Python `>=3.13`
- [uv](https://github.com/astral-sh/uv) (recommended)
- An OpenAI or OpenAI-compatible API key
- A MongoDB / MongoDB Atlas URI (optional locally; falls back to in-memory storage if unavailable)

## Environment Setup

1. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
2. Fill in your credentials in `.env`:
   ```env
   OPENAI_API_KEY=your_openai_api_key_here
   OPENAI_API_BASE=https://beta.hapuppy.com/v1
   MONGODB_URI=mongodb://localhost:27017
   MONGODB_DB_NAME=weather_agent_db
   ```
   > **Note:** Never commit `.env` to version control. Configure these environment variables in your hosting provider (e.g., FastAPI Cloud) for production deployments.

## Running Locally

### Using `uv` (Recommended)

```bash
uv sync
uv run uvicorn main:app --reload
```

Or run directly:

```bash
uv run python main.py
```

The API server starts at `http://127.0.0.1:8000`.

## API Endpoints

- **GET `/`**: Service info and status (`{"message": "Welcome to the Weather Agent API", "status": "running", "docs_url": "/docs"}`).
- **GET `/health`**: Health check (`{"status": "healthy"}`).
- **POST `/api/chat`**: Send a user message with an optional `thread_id`. Runs the LangGraph ReAct agent and returns `{"response": ..., "thread_id": ...}`.
- **GET `/api/sessions`**: List all chat sessions sorted by `updated_at` descending.
- **GET `/api/sessions/{thread_id}/history`**: Retrieve formatted conversation history (`user`, `assistant`, `system`, `tool`) for a thread.
- **DELETE `/api/sessions/{thread_id}`**: Delete session metadata and associated checkpoints.
- **GET `/docs`** / **GET `/redoc`**: Interactive OpenAPI documentation.

## Testing

```bash
uv run python test_db.py
uv run python test_api.py
```

## Project Structure

```text
backend/
├── agent.py          # LangGraph ReAct agent, system prompt, and Open-Meteo tools
├── database.py       # MongoDB Atlas connection, auto-reconnect, MemorySaver fallback, session CRUD
├── main.py           # FastAPI app, CORS configuration, and REST endpoints
├── pyproject.toml    # Dependencies and Python version config
├── test_api.py       # API endpoint tests (with mocked agent execution)
├── test_db.py        # Database/session CRUD verification script
└── .env.example      # Sample environment variable template
```
