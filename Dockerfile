# Dockerfile
FROM python:3.11.12-slim-bookworm

WORKDIR /app

# System dependencies
RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential curl \
 && rm -rf /var/lib/apt/lists/*

# Install Python deps
COPY requirements.txt .
RUN pip install --upgrade pip \
 && pip install --no-cache-dir -r requirements.txt

# App source
COPY backend /app/backend
COPY src /app/src
COPY public /app/public
COPY render.yaml /app/render.yaml
COPY run.py .


EXPOSE 8080

# Production entrypoint
CMD ["gunicorn", "run:app", "--bind=0.0.0.0:8080", "--workers=2", "--timeout=600"]
