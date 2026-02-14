"""
YAML configuration loader with environment variable substitution.

Loads the scanner pipeline configuration from a YAML file, supporting
``${VAR_NAME:default}`` syntax for injecting environment variables at
load time.  Validates the parsed structure into Pydantic models so that
the rest of the application receives strongly-typed configuration.
"""

import os
import re
from typing import Any, Dict, List, Literal, Optional

import structlog
import yaml
from pydantic import BaseModel, Field

LOGGER = structlog.getLogger(__name__)

_var_matcher = re.compile(r"\${([^}^{]+)}")
_tag_matcher = re.compile(r"[^$]*\${([^}^{]+)}.*")


# ---------------------------------------------------------------------------
# Pydantic configuration models
# ---------------------------------------------------------------------------

class RateLimitConfig(BaseModel):
    """Rate-limiting settings (backed by SlowAPI)."""
    enabled: bool = Field(default=False)
    limit: str = Field(default="100/minute")


class AuthConfig(BaseModel):
    """API authentication — HTTP Bearer token or HTTP Basic credentials."""
    type: Literal["http_bearer", "http_basic"] = Field()
    token: Optional[str] = Field(default=None)
    username: Optional[str] = Field(default=None)
    password: Optional[str] = Field(default=None)


class TracingConfig(BaseModel):
    """OpenTelemetry distributed-tracing exporter settings."""
    exporter: Literal["otel_http", "console"] = Field(default="console")
    endpoint: Optional[str] = Field(default=None)


class MetricsConfig(BaseModel):
    """OpenTelemetry / Prometheus metrics exporter settings."""
    exporter: Literal["otel_http", "prometheus", "console"] = Field(default="console")
    endpoint: Optional[str] = Field(default=None)


class AppConfig(BaseModel):
    """Top-level application behaviour settings."""
    name: Optional[str] = Field(default="LLM Guard API")
    log_level: Optional[str] = Field(default="INFO")
    log_json: Optional[bool] = Field(default=False)
    scan_fail_fast: Optional[bool] = Field(default=False)
    scan_prompt_timeout: Optional[int] = Field(default=10)
    scan_output_timeout: Optional[int] = Field(default=30)
    lazy_load: Optional[bool] = Field(default=False)


class ScannerConfig(BaseModel):
    """A single scanner entry: class name + optional parameters."""
    type: str
    params: Optional[Dict] = Field(default_factory=dict)


class Config(BaseModel):
    """Root configuration object parsed from the YAML file."""
    input_scanners: List[ScannerConfig] = Field()
    output_scanners: List[ScannerConfig] = Field()
    rate_limit: RateLimitConfig = Field(default_factory=RateLimitConfig)
    auth: Optional[AuthConfig] = Field(default=None)
    app: AppConfig = Field(default_factory=AppConfig)
    tracing: Optional[TracingConfig] = Field(default=None)
    metrics: Optional[MetricsConfig] = Field(default=None)


# ---------------------------------------------------------------------------
# YAML loading with environment-variable substitution
# ---------------------------------------------------------------------------

def _path_constructor(_loader: Any, node: Any) -> str:
    """Replace ``${VAR:default}`` placeholders with environment values."""

    def replace_fn(match: re.Match) -> str:
        envparts = f"{match.group(1)}:".split(":")
        return os.environ.get(envparts[0], envparts[1])

    return _var_matcher.sub(replace_fn, node.value)


def load_yaml(filename: str) -> dict:
    """Load a YAML file, resolving ``${ENV_VAR:default}`` placeholders.

    Args:
        filename: Path to the YAML configuration file.

    Returns:
        Parsed dictionary, or an empty dict on error.
    """
    yaml.add_implicit_resolver("!envvar", _tag_matcher, None, yaml.SafeLoader)
    yaml.add_constructor("!envvar", _path_constructor, yaml.SafeLoader)
    try:
        with open(filename, "r") as f:
            return yaml.safe_load(f.read())
    except (FileNotFoundError, PermissionError, yaml.YAMLError) as exc:
        LOGGER.error("Error loading YAML file", exception=exc)
        return dict()


def get_config(file_name: str) -> Optional[Config]:
    """Parse and validate the configuration YAML into a :class:`Config`.

    Args:
        file_name: Path to the YAML configuration file.

    Returns:
        A validated ``Config`` instance, or ``None`` if loading failed.
    """
    LOGGER.debug("Loading config file", file_name=file_name)

    conf = load_yaml(file_name)
    if conf == {}:
        return None

    return Config(**conf)
