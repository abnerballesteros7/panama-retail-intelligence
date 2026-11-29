# PRI container image. Keep this image independent from any cloud provider.
FROM python:3.13-slim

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
RUN python -m pip install --upgrade pip \
    && python -m pip install -r requirements.txt

# Copy application code and the synthetic demo dataset.
COPY . .

# Run as a non-root user.
RUN useradd --create-home --uid 10001 pri \
    && mkdir -p /app/.streamlit \
    && chown -R pri:pri /app

USER pri

EXPOSE 8501

CMD ["python", "docker/entrypoint.py"]
