FROM python:3.12-slim

WORKDIR /app

# System deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    git curl && \
    rm -rf /var/lib/apt/lists/*

# Python deps
COPY requirements.txt pyproject.toml ./
RUN pip install --no-cache-dir -r requirements.txt && \
    pip install --no-cache-dir -e .

# Copy source
COPY . .

# Ports: API (8000), Dashboard (8501)
EXPOSE 8000 8501

ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1

# Default: run the API server
CMD ["python", "-m", "uvicorn", "aigl.api.app:app", "--host", "0.0.0.0", "--port", "8000"]

# Usage:
#   docker build -t ai-governance-lab .
#   docker run --env-file .env -p 8000:8000 ai-governance-lab
#   docker run --env-file .env -p 8501:8501 ai-governance-lab streamlit run viz_app2.py --server.address 0.0.0.0
#   docker run --env-file .env ai-governance-lab python examples/01_quick_start.py
