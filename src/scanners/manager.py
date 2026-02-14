"""
Scanner lifecycle management: loading, configuration, and async execution.

Scanners are loaded from the YAML configuration at startup (or lazily on the
first request when ``lazy_load`` is enabled).  Each scanner can optionally
override its underlying HuggingFace model path, batch size, and max-length
through the ``params`` dictionary in the YAML.

Two execution modes are provided:

* **Sequential** (used by ``/analyze/*``) — scanners run in order and can
  modify (sanitise) the text between steps.
* **Parallel** (used by ``/scan/*``) — scanners run concurrently via
  ``asyncio.to_thread`` for lower latency, but do not sanitise.
"""

import asyncio
import time
from typing import Dict, List, Optional, Tuple

import structlog
import torch
from opentelemetry import metrics

from llm_guard import input_scanners, output_scanners
from llm_guard.input_scanners.anonymize_helpers import DEBERTA_AI4PRIVACY_v2_CONF
from llm_guard.input_scanners.ban_code import MODEL_SM as BAN_CODE_MODEL
from llm_guard.input_scanners.ban_competitors import MODEL_V1 as BAN_COMPETITORS_MODEL
from llm_guard.input_scanners.ban_topics import MODEL_DEBERTA_BASE_V2 as BAN_TOPICS_MODEL
from llm_guard.input_scanners.base import Scanner as InputScanner
from llm_guard.input_scanners.code import DEFAULT_MODEL as CODE_MODEL
from llm_guard.input_scanners.gibberish import DEFAULT_MODEL as GIBBERISH_MODEL
from llm_guard.input_scanners.language import DEFAULT_MODEL as LANGUAGE_MODEL
from llm_guard.input_scanners.prompt_injection import V2_MODEL as PROMPT_INJECTION_MODEL
from llm_guard.input_scanners.toxicity import DEFAULT_MODEL as TOXICITY_MODEL
from llm_guard.model import Model
from llm_guard.output_scanners.base import Scanner as OutputScanner
from llm_guard.output_scanners.bias import DEFAULT_MODEL as BIAS_MODEL
from llm_guard.output_scanners.malicious_urls import DEFAULT_MODEL as MALICIOUS_URLS_MODEL
from llm_guard.output_scanners.no_refusal import DEFAULT_MODEL as NO_REFUSAL_MODEL
from llm_guard.output_scanners.relevance import MODEL_EN_BGE_SMALL as RELEVANCE_MODEL
from llm_guard.vault import Vault

from src.config.loader import ScannerConfig
from src.observability.monitoring import get_resource_utilization

torch.set_num_threads(1)

LOGGER = structlog.getLogger(__name__)

meter = metrics.get_meter_provider().get_meter(__name__)
scanners_valid_counter = meter.create_counter(
    name="scanners.valid",
    unit="1",
    description="measures the number of valid scanners",
)

# ---------------------------------------------------------------------------
# Scanner factory helpers
# ---------------------------------------------------------------------------

_INPUT_ONNX_SCANNERS = {
    "Anonymize", "BanCode", "BanTopics", "Code", "EmotionDetection",
    "Gibberish", "Language", "PromptInjection", "Toxicity",
}

_OUTPUT_ONNX_SCANNERS = {
    "BanCode", "BanTopics", "Bias", "Code", "EmotionDetection",
    "Language", "LanguageSame", "MaliciousURLs", "NoRefusal",
    "FactualConsistency", "Gibberish", "Relevance", "Sensitive", "Toxicity",
}


def _configure_model(model: Model, scanner_config: Optional[Dict]) -> None:
    """Apply optional model overrides from the scanner YAML params."""
    if scanner_config is None:
        scanner_config = {}

    if "model_path" in scanner_config and scanner_config["model_path"] is not None:
        model.path = scanner_config["model_path"]
        model.onnx_path = scanner_config["model_path"]
        model.onnx_subfolder = ""
        model.kwargs = {"local_files_only": True}
        scanner_config.pop("model_path")

    if "model_batch_size" in scanner_config:
        model.pipeline_kwargs["batch_size"] = scanner_config["model_batch_size"]
        scanner_config.pop("model_batch_size")

    if "model_max_length" in scanner_config and scanner_config["model_max_length"] > 0:
        model.pipeline_kwargs["max_length"] = scanner_config["model_max_length"]
        scanner_config.pop("model_max_length")

    if (
        "model_onnx_file_name" in scanner_config
        and scanner_config["model_onnx_file_name"] is not None
    ):
        model.onnx_filename = scanner_config["model_onnx_file_name"]
        scanner_config.pop("model_onnx_file_name")


# Mapping from scanner name to (default model constant, config key).
_INPUT_MODEL_MAP: Dict[str, Tuple] = {
    "BanCode": (BAN_CODE_MODEL, "model"),
    "BanTopics": (BAN_TOPICS_MODEL, "model"),
    "BanCompetitors": (BAN_COMPETITORS_MODEL, "model"),
    "Code": (CODE_MODEL, "model"),
    "Gibberish": (GIBBERISH_MODEL, "model"),
    "Language": (LANGUAGE_MODEL, "model"),
    "PromptInjection": (PROMPT_INJECTION_MODEL, "model"),
    "Toxicity": (TOXICITY_MODEL, "model"),
}

_OUTPUT_MODEL_MAP: Dict[str, Tuple] = {
    "BanCode": (BAN_CODE_MODEL, "model"),
    "BanCompetitors": (BAN_COMPETITORS_MODEL, "model"),
    "BanTopics": (BAN_TOPICS_MODEL, "model"),
    "FactualConsistency": (BAN_TOPICS_MODEL, "model"),
    "Bias": (BIAS_MODEL, "model"),
    "Code": (CODE_MODEL, "model"),
    "Language": (LANGUAGE_MODEL, "model"),
    "LanguageSame": (LANGUAGE_MODEL, "model"),
    "MaliciousURLs": (MALICIOUS_URLS_MODEL, "model"),
    "NoRefusal": (NO_REFUSAL_MODEL, "model"),
    "Gibberish": (GIBBERISH_MODEL, "model"),
    "Relevance": (RELEVANCE_MODEL, "model"),
    "Toxicity": (TOXICITY_MODEL, "model"),
}


def _get_input_scanner(
    scanner_name: str,
    scanner_config: Optional[Dict],
    *,
    vault: Vault,
) -> InputScanner:
    """Instantiate a single input scanner by name."""
    if scanner_config is None:
        scanner_config = {}

    if scanner_name == "Anonymize":
        scanner_config["vault"] = vault

    if scanner_name in _INPUT_ONNX_SCANNERS:
        scanner_config["use_onnx"] = True

    if scanner_name == "Anonymize":
        _configure_model(DEBERTA_AI4PRIVACY_v2_CONF["DEFAULT_MODEL"], scanner_config)
        scanner_config["recognizer_conf"] = DEBERTA_AI4PRIVACY_v2_CONF
    elif scanner_name in _INPUT_MODEL_MAP:
        model_obj, key = _INPUT_MODEL_MAP[scanner_name]
        _configure_model(model_obj, scanner_config)
        scanner_config[key] = model_obj
    elif scanner_name == "EmotionDetection":
        from llm_guard.input_scanners.emotion_detection import (
            DEFAULT_MODEL as EMOTION_DETECTION_MODEL,
        )
        _configure_model(EMOTION_DETECTION_MODEL, scanner_config)
        scanner_config["model"] = EMOTION_DETECTION_MODEL

    return input_scanners.get_scanner_by_name(scanner_name, scanner_config)


def _get_output_scanner(
    scanner_name: str,
    scanner_config: Optional[Dict],
    *,
    vault: Vault,
) -> OutputScanner:
    """Instantiate a single output scanner by name."""
    if scanner_config is None:
        scanner_config = {}

    if scanner_name == "Deanonymize":
        scanner_config["vault"] = vault

    if scanner_name in _OUTPUT_ONNX_SCANNERS:
        scanner_config["use_onnx"] = True

    if scanner_name == "Sensitive":
        _configure_model(DEBERTA_AI4PRIVACY_v2_CONF["DEFAULT_MODEL"], scanner_config)
        scanner_config["recognizer_conf"] = DEBERTA_AI4PRIVACY_v2_CONF
    elif scanner_name in _OUTPUT_MODEL_MAP:
        model_obj, key = _OUTPUT_MODEL_MAP[scanner_name]
        _configure_model(model_obj, scanner_config)
        scanner_config[key] = model_obj
    elif scanner_name == "EmotionDetection":
        from llm_guard.input_scanners.emotion_detection import (
            DEFAULT_MODEL as EMOTION_DETECTION_MODEL,
        )
        _configure_model(EMOTION_DETECTION_MODEL, scanner_config)
        scanner_config["model"] = EMOTION_DETECTION_MODEL

    return output_scanners.get_scanner_by_name(scanner_name, scanner_config)


# ---------------------------------------------------------------------------
# Public scanner-loading functions
# ---------------------------------------------------------------------------

def get_input_scanners(
    scanners: List[ScannerConfig], vault: Vault
) -> List[InputScanner]:
    """Load all configured input scanners.

    Args:
        scanners: List of scanner configurations from the YAML file.
        vault: Shared :class:`Vault` for anonymisation state.

    Returns:
        Ordered list of initialised input-scanner instances.
    """
    loaded = []
    for scanner in scanners:
        LOGGER.debug(
            "Loading input scanner",
            scanner=scanner.type,
            **get_resource_utilization(),
        )
        loaded.append(
            _get_input_scanner(scanner.type, scanner.params, vault=vault)
        )
    return loaded


def get_output_scanners(
    scanners: List[ScannerConfig], vault: Vault
) -> List[OutputScanner]:
    """Load all configured output scanners.

    Args:
        scanners: List of scanner configurations from the YAML file.
        vault: Shared :class:`Vault` for deanonymisation state.

    Returns:
        Ordered list of initialised output-scanner instances.
    """
    loaded = []
    for scanner in scanners:
        LOGGER.debug(
            "Loading output scanner",
            scanner=scanner.type,
            **get_resource_utilization(),
        )
        loaded.append(
            _get_output_scanner(scanner.type, scanner.params, vault=vault)
        )
    return loaded


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class InputIsInvalid(Exception):
    """Raised when a scanner deems the input invalid."""

    def __init__(self, scanner_name: str, input_text: str, risk_score: float):
        self.scanner_name = scanner_name
        self.input = input_text
        self.risk_score = risk_score

    def __str__(self) -> str:
        return (
            f"Input is invalid based on {self.scanner_name}: "
            f"{self.input} (risk score: {self.risk_score})"
        )


# ---------------------------------------------------------------------------
# Async / parallel scanning helpers
# ---------------------------------------------------------------------------

def scan_prompt_single(
    scanner: InputScanner, prompt: str
) -> Tuple[str, float]:
    """Run a single input scanner synchronously.

    Raises:
        InputIsInvalid: If the scanner reports the prompt as invalid.
    """
    start = time.time()
    _sanitized, is_valid, risk_score = scanner.scan(prompt)
    elapsed = time.time() - start

    name = type(scanner).__name__
    LOGGER.debug(
        "Input scanner completed",
        scanner=name,
        is_valid=is_valid,
        elapsed_time_seconds=round(elapsed, 2),
    )
    scanners_valid_counter.add(
        1, {"source": "input", "valid": is_valid, "scanner": name}
    )

    if not is_valid:
        raise InputIsInvalid(name, prompt, risk_score)

    return name, risk_score


async def ascan_prompt(
    scanner: InputScanner, prompt: str
) -> Tuple[str, float]:
    """Run a single input scanner in a background thread."""
    return await asyncio.to_thread(scan_prompt_single, scanner, prompt)


def scan_output_single(
    scanner: OutputScanner, prompt: str, output: str
) -> Tuple[str, float]:
    """Run a single output scanner synchronously.

    Raises:
        InputIsInvalid: If the scanner reports the output as invalid.
    """
    start = time.time()
    _sanitized, is_valid, risk_score = scanner.scan(prompt, output)
    elapsed = time.time() - start

    name = type(scanner).__name__
    LOGGER.debug(
        "Output scanner completed",
        scanner=name,
        is_valid=is_valid,
        elapsed_time_seconds=round(elapsed, 6),
    )
    scanners_valid_counter.add(
        1, {"source": "output", "valid": is_valid, "scanner": name}
    )

    if not is_valid:
        raise InputIsInvalid(name, output, risk_score)

    return name, risk_score


async def ascan_output(
    scanner: OutputScanner, prompt: str, output: str
) -> Tuple[str, float]:
    """Run a single output scanner in a background thread."""
    return await asyncio.to_thread(scan_output_single, scanner, prompt, output)
