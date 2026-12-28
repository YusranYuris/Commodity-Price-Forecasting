FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    API_DB_SSLROOTCERT=/app/certs/prod-supabase.crt

WORKDIR /app

# Install backend dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Create a non-root application user
RUN useradd --create-home --uid 10001 appuser

# Copy application source code
COPY app/ ./app/

# Copy the Supabase CA certificate
COPY certs/prod-supabase.crt ./certs/prod-supabase.crt

# Store release information
ARG APP_GIT_SHA=local
ENV APP_GIT_SHA=${APP_GIT_SHA}

USER appuser

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]