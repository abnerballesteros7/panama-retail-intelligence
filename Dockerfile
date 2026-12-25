# PRI container image. Keep this image independent from any cloud provider.
FROM python:3.14.10-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_SERVER_ADDRESS=0.0.0.0 \
    STREAMLIT_SERVER_PORT=8501 \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

WORKDIR /app

# Install Python dependencies in a dedicated layer for better build caching.
COPY requirements.txt ./requirements.txt
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential libstdc++6 \
    && apt-mark manual libstdc++6 \
    && python -m pip install --upgrade pip \
    && python -m pip install -r requirements.txt \
    && apt-get purge -y --auto-remove build-essential \
    && rm -rf /var/lib/apt/lists/*

# Copy only the files allowed by .dockerignore.
COPY . .

# Run as a non-root user.
RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin pri \
    && mkdir -p /app/.streamlit \
    && chown -R pri:pri /app

USER pri

EXPOSE 8501

# Streamlit exposes a lightweight health endpoint for container orchestration.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=3).read()"]

CMD ["python", "docker/entrypoint.py"]
