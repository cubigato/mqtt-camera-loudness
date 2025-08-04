# Use Debian slim as base image for smaller size with pinned version
FROM debian:12.8-slim

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Install system dependencies (versions pinned by Debian 12 release)
RUN apt-get update && apt-get install -y \
    python3 \
    python3-pip \
    python3-venv \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

# Install uv package manager with pinned version for reproducibility
RUN curl -LsSf https://astral.sh/uv/0.5.4/install.sh | sh
ENV PATH="/root/.cargo/bin:$PATH"

# Create application directory
WORKDIR /app

# Create non-root user for security
RUN useradd --create-home --shell /bin/bash --user-group mqtt-loudness

# Copy project files
COPY pyproject.toml uv.lock ./
COPY src/ ./src/
COPY README.md LICENSE ./

# Install dependencies using uv
RUN uv sync --frozen

# Install the application (production build, not editable for reproducible deployment)
RUN uv pip install .

# Create data directory and set permissions
RUN mkdir -p /data && \
    chown -R mqtt-loudness:mqtt-loudness /app /data

# Switch to non-root user
USER mqtt-loudness

# Expose default web port (can be overridden via config)
EXPOSE 8080

# Create volume for persistent data
VOLUME ["/data"]

# Health check that tries common ports (8080 default, 8081 alternative)
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8080/api/status || curl -f http://localhost:8081/api/status || exit 1

# Default command
CMD ["mqtt-camera-loudness", "-c", "/app/config.yml"]
