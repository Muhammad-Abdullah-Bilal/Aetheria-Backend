# Weather Agent Backend

A simple FastAPI backend for the Weather Agent application.

## Prerequisites

- [uv](https://github.com/astral-sh/uv) (recommended) or Python 3.13+

## Getting Started

### Using uv (Recommended)

1. Install dependencies (if not already done):
   ```bash
   uv sync
   ```

2. Run the development server:
   ```bash
   uv run python main.py
   ```

### Using standard pip

1. Create a virtual environment and activate it:
   ```bash
   python -m venv .venv
   # Windows:
   .venv\Scripts\activate
   # macOS/Linux:
   source .venv/bin/activate
   ```

2. Install dependencies:
   ```bash
   pip install fastapi uvicorn
   ```

3. Run the development server:
   ```bash
   python main.py
   ```

The backend will start on [http://127.0.0.1:8000](http://127.0.0.1:8000).

## API Endpoints

- **GET `/`**: Welcome message and API status.
- **GET `/health`**: Health check status.
- **GET `/docs`**: Interactive API documentation (Swagger UI).
- **GET `/redoc`**: Alternative API documentation.
