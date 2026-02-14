"""Tests for configuration loading and validation."""

import os
import tempfile

import pytest

from src.config.loader import (
    AppConfig,
    AuthConfig,
    Config,
    MetricsConfig,
    RateLimitConfig,
    ScannerConfig,
    TracingConfig,
    get_config,
    load_yaml,
)


def _write_yaml(content: str) -> str:
    """Write YAML content to a temporary file and return its path."""
    tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".yml", delete=False)
    tmp.write(content)
    tmp.close()
    return tmp.name


class TestLoadYaml:
    def test_load_valid_yaml(self):
        path = _write_yaml("key: value\nnested:\n  a: 1\n")
        result = load_yaml(path)
        assert result == {"key": "value", "nested": {"a": 1}}
        os.unlink(path)

    def test_load_missing_file(self):
        result = load_yaml("/nonexistent/path.yml")
        assert result == {}

    def test_env_var_substitution(self):
        os.environ["TEST_LLM_GUARD_VAR"] = "hello"
        path = _write_yaml("val: ${TEST_LLM_GUARD_VAR:default}\n")
        result = load_yaml(path)
        assert result["val"] == "hello"
        os.unlink(path)
        del os.environ["TEST_LLM_GUARD_VAR"]

    def test_env_var_default(self):
        path = _write_yaml("val: ${NONEXISTENT_VAR_12345:fallback}\n")
        result = load_yaml(path)
        assert result["val"] == "fallback"
        os.unlink(path)


class TestConfigModels:
    def test_app_config_defaults(self):
        cfg = AppConfig()
        assert cfg.name == "LLM Guard API"
        assert cfg.log_level == "INFO"
        assert cfg.scan_fail_fast is False
        assert cfg.lazy_load is False

    def test_auth_config_bearer(self):
        cfg = AuthConfig(type="http_bearer", token="secret")
        assert cfg.type == "http_bearer"
        assert cfg.token == "secret"

    def test_scanner_config(self):
        cfg = ScannerConfig(type="Toxicity", params={"threshold": 0.9})
        assert cfg.type == "Toxicity"
        assert cfg.params["threshold"] == 0.9

    def test_full_config(self):
        cfg = Config(
            input_scanners=[ScannerConfig(type="Toxicity")],
            output_scanners=[ScannerConfig(type="Bias")],
        )
        assert len(cfg.input_scanners) == 1
        assert len(cfg.output_scanners) == 1
        assert cfg.rate_limit.enabled is False


class TestGetConfig:
    def test_valid_config(self):
        yaml_content = """
app:
  name: Test API
  log_level: DEBUG
input_scanners:
  - type: Toxicity
    params:
      threshold: 0.9
output_scanners:
  - type: Bias
    params:
      threshold: 0.8
"""
        path = _write_yaml(yaml_content)
        config = get_config(path)
        assert config is not None
        assert config.app.name == "Test API"
        assert len(config.input_scanners) == 1
        assert config.input_scanners[0].type == "Toxicity"
        os.unlink(path)

    def test_missing_config(self):
        config = get_config("/nonexistent.yml")
        assert config is None
