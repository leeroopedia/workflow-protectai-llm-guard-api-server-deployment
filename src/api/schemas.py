"""
Pydantic request and response models for the scanning API.

Two pairs of endpoints are provided:

* **Analyze** (``/analyze/prompt``, ``/analyze/output``) — sequential scanning
  that returns sanitised text plus per-scanner risk scores.
* **Scan** (``/scan/prompt``, ``/scan/output``) — parallel scanning that
  returns only validity and risk scores without sanitising.
"""

from typing import Dict, List

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Prompt endpoints
# ---------------------------------------------------------------------------

class ScanPromptRequest(BaseModel):
    """Request body for ``POST /scan/prompt``."""
    prompt: str = Field(title="Prompt")
    scanners_suppress: List[str] = Field(
        title="Scanners to suppress", default=[]
    )


class ScanPromptResponse(BaseModel):
    """Response body for ``POST /scan/prompt``."""
    is_valid: bool = Field(title="Whether the prompt is safe")
    scanners: Dict[str, float] = Field(
        title="Risk scores of individual scanners"
    )


class AnalyzePromptRequest(ScanPromptRequest):
    """Request body for ``POST /analyze/prompt`` (same as scan)."""
    pass


class AnalyzePromptResponse(ScanPromptResponse):
    """Response body for ``POST /analyze/prompt`` — adds sanitised text."""
    sanitized_prompt: str = Field(title="Sanitized prompt")


# ---------------------------------------------------------------------------
# Output endpoints
# ---------------------------------------------------------------------------

class ScanOutputRequest(BaseModel):
    """Request body for ``POST /scan/output``."""
    prompt: str = Field(title="Prompt")
    output: str = Field(title="Model output")
    scanners_suppress: List[str] = Field(
        title="Scanners to suppress", default=[]
    )


class ScanOutputResponse(BaseModel):
    """Response body for ``POST /scan/output``."""
    is_valid: bool = Field(title="Whether the output is safe")
    scanners: Dict[str, float] = Field(
        title="Risk scores of individual scanners"
    )


class AnalyzeOutputRequest(ScanOutputRequest):
    """Request body for ``POST /analyze/output`` (same as scan)."""
    pass


class AnalyzeOutputResponse(ScanOutputResponse):
    """Response body for ``POST /analyze/output`` — adds sanitised text."""
    sanitized_output: str = Field(title="Sanitized output")
