FROM python:3.10-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app

# libgomp1 is required by XGBoost on Debian slim images
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r requirements.txt

COPY .streamlit/ ./.streamlit/
COPY dashboard/ ./dashboard/
COPY models/ ./models/
COPY scripts/ ./scripts/
COPY sql/ ./sql/
COPY src/ ./src/
COPY data/ ./data/
COPY app.py ./

RUN mkdir -p /app/data

EXPOSE 8000 8501

CMD ["uvicorn", "src.api:app", "--host", "0.0.0.0", "--port", "8000"]
