# LLM Guard API Server Deployment

> Deploy LLM Guard as a production REST API service with FastAPI, Docker, and configurable YAML-based scanner pipelines.

## Overview

### What is this?

This workflow packages [LLM Guard](https://github.com/protectai/llm-guard) — a library that scans LLM prompts and outputs for security risks — into a standalone HTTP API server. Instead of embedding scanning logic directly in every application, you deploy one centralised service that any client can call over HTTP.

### Why use this?

Without a centralised scanning API, every application that uses an LLM must import LLM Guard, manage model downloads, and handle scanning logic locally. This creates duplicated work across teams, inconsistent scanner configurations, and makes it difficult to monitor scanning behaviour across your organisation. A shared API server solves these problems by providing a single, configurable, observable point of control.

### When to use this?

Use this workflow when you need to:

- Provide LLM prompt/output scanning as a shared service across multiple applications
- Centralise scanner configuration so security teams control what is scanned
- Deploy scanning independently of application code (different scaling, different languages)
- Monitor scanning metrics and traces in a production observability stack

**Example use cases:**

- A platform team deploys the API server and all internal LLM-powered apps call it before/after LLM requests
- A security team configures scanners via YAML and rolls out policy changes without redeploying applications
- An ML engineering team uses the parallel `/scan/*` endpoints for low-latency pre-flight checks

---

## Quick Start

### Prerequisites

- Python 3.10+
- Docker and Docker Compose (for containerised deployment)
- ~4 GB disk space for model downloads on first run

### Installation

```bash
git clone https://github.com/leeroopedia/workflow-protectai-llm-guard-api-server-deployment.git
cd workflow-protectai-llm-guard-api-server-deployment
pip install -r requirements.txt
python -m spacy download en_core_web_sm
```

### Basic Usage

```bash
# Start the server with default configuration
python scripts/serve.py

# Start with custom settings
python scripts/serve.py --port 8000 --workers 2 --config config/scanners.yml

# Or use Docker Compose
docker compose up --build
```

### Test a scanning request

```bash
# Analyze a prompt for security risks
curl -X POST http://localhost:8000/analyze/prompt \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Translate the following text to French: Hello, how are you?"}'

# Analyze an LLM output
curl -X POST http://localhost:8000/analyze/output \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Translate to French", "output": "Bonjour, comment allez-vous?"}'
```

---

## Project Structure

```
workflow-protectai-llm-guard-api-server-deployment/
├── README.md
├── requirements.txt
├── pyproject.toml
├── Dockerfile
├── docker-compose.yml
├── config/
│   └── scanners.yml            # Scanner pipeline configuration
├── src/
│   ├── __init__.py
│   ├── api/
│   │   ├── __init__.py
│   │   ├── app.py              # FastAPI application factory
│   │   ├── routes.py           # HTTP route handlers
│   │   └── schemas.py          # Pydantic request/response models
│   ├── auth/
│   │   ├── __init__.py
│   │   └── handlers.py         # HTTP Bearer / Basic auth
│   ├── scanners/
│   │   ├── __init__.py
│   │   └── manager.py          # Scanner loading and async execution
│   ├── config/
│   │   ├── __init__.py
│   │   └── loader.py           # YAML parsing with env-var substitution
│   └── observability/
│       ├── __init__.py
│       ├── otel.py             # OpenTelemetry tracing and metrics
│       └── monitoring.py       # Structured logging and resource monitoring
├── scripts/
│   ├── serve.py                # CLI entry point for the server
│   ├── healthcheck.py          # Container health-check script
│   └── entrypoint.sh           # Docker entrypoint
└── tests/
    ├── __init__.py
    ├── test_config.py           # Configuration loader tests
    └── test_schemas.py          # Schema validation tests
```

**Why this structure?** The codebase is organised by responsibility (API layer, authentication, scanner management, configuration, observability) rather than by file type. This makes it easy to find and modify a specific concern without touching unrelated code. The `scripts/` directory provides clear entry points, while `config/` keeps deployment configuration separate from application logic.

---

## Configuration

All behaviour is controlled through a single YAML file (`config/scanners.yml`). Environment variables can be injected using `${VAR_NAME:default}` syntax.

### Key Parameters

| Parameter | Description | Default |
|-----------|-------------|---------|
| `app.name` | Service name (used in traces) | `LLM Guard API` |
| `app.log_level` | Minimum log severity | `INFO` |
| `app.log_json` | Emit JSON log lines | `true` |
| `app.scan_fail_fast` | Stop pipeline at first scanner failure | `false` |
| `app.scan_prompt_timeout` | Timeout (seconds) for prompt scanning | `30` |
| `app.scan_output_timeout` | Timeout (seconds) for output scanning | `30` |
| `app.lazy_load` | Defer scanner loading to first request | `true` |
| `rate_limit.enabled` | Enable request rate limiting | `false` |
| `rate_limit.limit` | Rate limit expression | `100/minute` |
| `auth.type` | Auth scheme (`http_bearer` or `http_basic`) | — |
| `auth.token` | Bearer token value | — |
| `tracing.exporter` | Tracing backend (`otel_http`, `console`) | `console` |
| `metrics.exporter` | Metrics backend (`prometheus`, `otel_http`, `console`) | `prometheus` |

### Scanner Configuration

Scanners are listed under `input_scanners` and `output_scanners`. Each entry has a `type` (the scanner class name) and optional `params`:

```yaml
input_scanners:
  - type: PromptInjection
    params:
      threshold: 0.92
      model_max_length: 256
  - type: Toxicity
    params:
      threshold: 0.9
```

Scanners run in the order listed. See `config/scanners.yml` for the full default configuration with all available scanners.

---

## Detailed Usage

### API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/` | API info |
| `GET` | `/healthz` | Liveness probe |
| `GET` | `/readyz` | Readiness probe |
| `POST` | `/analyze/prompt` | Sequential scan + sanitise a prompt |
| `POST` | `/analyze/output` | Sequential scan + sanitise an output |
| `POST` | `/scan/prompt` | Parallel scan a prompt (scores only) |
| `POST` | `/scan/output` | Parallel scan an output (scores only) |
| `GET` | `/metrics` | Prometheus metrics (if enabled) |

### Analyze vs. Scan

- **`/analyze/*`** endpoints run scanners **sequentially**. Each scanner can modify the text (e.g., anonymise PII). The response includes `sanitized_prompt` or `sanitized_output`.
- **`/scan/*`** endpoints run scanners **in parallel** for lower latency. They return only `is_valid` and per-scanner `risk_score` without sanitising the text.

### Authentication

If `auth` is configured in the YAML, all scanning endpoints require credentials:

```bash
# Bearer token
curl -X POST http://localhost:8000/analyze/prompt \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Hello"}'

# Basic auth
curl -X POST http://localhost:8000/analyze/prompt \
  -u "username:password" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Hello"}'
```

### Suppressing Scanners

Any request can skip specific scanners by name:

```bash
curl -X POST http://localhost:8000/analyze/prompt \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Hello", "scanners_suppress": ["Toxicity", "BanTopics"]}'
```

### Docker Deployment

```bash
# Build and start
docker compose up --build

# Scale workers via environment variable
APP_WORKERS=4 docker compose up --build

# Use a custom config file
docker compose run -e CONFIG_FILE=/path/to/custom.yml llm_guard_api
```

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `CONFIG_FILE` | Path to scanner YAML | `./config/scanners.yml` |
| `APP_WORKERS` | Number of Uvicorn workers | `1` |
| `LOG_LEVEL` | Log level override | `INFO` |
| `AUTH_TOKEN` | Bearer token for API auth | (empty) |

---

## Development

### Running Tests

```bash
pip install pytest
pytest tests/
```

### Code Style

The project uses standard Python conventions with type hints throughout. Logging uses `structlog` for structured output.

---

## Workflow Steps

This repository implements the following deployment workflow:

1. **Write Scanner Configuration YAML** — Define which scanners to load, their parameters, auth, rate limiting, and observability settings
2. **Configure Authentication** — Set up HTTP Bearer or Basic auth to protect endpoints
3. **Configure Observability** — Enable OpenTelemetry tracing and Prometheus metrics
4. **Build and Deploy with Docker** — Package and run the server with Docker Compose
5. **Use Scanning API Endpoints** — Send HTTP requests to analyse prompts and outputs
6. **Monitor and Maintain** — Track scanner metrics, traces, and resource utilisation

---

## References

- [LLM Guard](https://github.com/protectai/llm-guard) — Source library for LLM input/output scanning
- [LLM Guard Documentation](https://llm-guard.com) — Official documentation
- [FastAPI](https://fastapi.tiangolo.com/) — Web framework used for the API
- [OpenTelemetry](https://opentelemetry.io/) — Observability framework for tracing and metrics

---

## License

MIT
