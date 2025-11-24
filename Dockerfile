# Multi-stage build for optimized image size
# Використовуємо AS (великими), щоб прибрати попередження
FROM python:3.11-slim AS builder

# Set working directory
WORKDIR /app

# Install system dependencies required for building Python packages
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    build-essential \
    libpq-dev \
    libssl-dev \
    libffi-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements file
COPY requirements.txt .

# Install Python dependencies
# !!! ВАЖЛИВО: додано прапорець --user, щоб пакети падали в /root/.local
RUN pip install --user --default-timeout=1000 --no-cache-dir -r requirements.txt -i https://pypi.org/simple

# Final stage - runtime image
FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install runtime dependencies only
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    && rm -rf /var/lib/apt/lists/*

# Copy Python dependencies from builder stage
# Тепер це спрацює, бо ми використали --user у попередньому етапі
COPY --from=builder /root/.local /root/.local

# Make sure scripts in .local are usable
ENV PATH=/root/.local/bin:$PATH

# Create necessary directories with proper permissions
RUN mkdir -p /app/chroma_db /app/temp_downloads /app/app/templates \
    && chmod -R 755 /app

# Copy application code (cache/clean is included since cache/ is not in .dockerignore)
COPY . .

# Populate ChromaDB - run from scripts directory so relative paths work correctly
RUN cd scripts && python chroma_fill.py

# Expose the port the app runs on
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD python -c "import requests; requests.get('http://localhost:8000/', timeout=5)" || exit 1

# Command to run the application
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips=*"]