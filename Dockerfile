# Use the Python 3.12 slim image
FROM python:3.12-slim

LABEL org.opencontainers.image.source=https://github.com/protectai/llm-guard
LABEL org.opencontainers.image.description="LLM Guard API Server"
LABEL org.opencontainers.image.licenses=MIT

# Install system packages needed for building
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && apt-get clean && rm -rf /var/lib/apt/lists/*

RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH

# Unbuffered Python output for container logs
ENV PYTHONUNBUFFERED=1
# Do not write .pyc files
ENV PYTHONDONTWRITEBYTECODE=1

WORKDIR $HOME/app

# Copy dependency files first for layer caching
COPY --chown=user:user requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

RUN python -m spacy download en_core_web_sm

# Copy application code
COPY --chown=user:user src/ ./src/
COPY --chown=user:user config/scanners.yml ./config/scanners.yml
COPY --chown=user:user scripts/entrypoint.sh ./entrypoint.sh

RUN chmod +x ./entrypoint.sh

ENV PYTHONPATH=$HOME/app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python scripts/healthcheck.py || exit 1

ENTRYPOINT ["./entrypoint.sh"]
