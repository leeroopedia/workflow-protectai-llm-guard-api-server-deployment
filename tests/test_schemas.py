"""Tests for API request/response schemas."""

from src.api.schemas import (
    AnalyzeOutputRequest,
    AnalyzeOutputResponse,
    AnalyzePromptRequest,
    AnalyzePromptResponse,
    ScanOutputRequest,
    ScanOutputResponse,
    ScanPromptRequest,
    ScanPromptResponse,
)


class TestPromptSchemas:
    def test_scan_prompt_request(self):
        req = ScanPromptRequest(prompt="Hello world")
        assert req.prompt == "Hello world"
        assert req.scanners_suppress == []

    def test_scan_prompt_request_with_suppress(self):
        req = ScanPromptRequest(
            prompt="Hello", scanners_suppress=["Toxicity"]
        )
        assert req.scanners_suppress == ["Toxicity"]

    def test_scan_prompt_response(self):
        resp = ScanPromptResponse(
            is_valid=True, scanners={"Toxicity": 0.1}
        )
        assert resp.is_valid is True
        assert resp.scanners["Toxicity"] == 0.1

    def test_analyze_prompt_response(self):
        resp = AnalyzePromptResponse(
            is_valid=True,
            scanners={"Toxicity": 0.05},
            sanitized_prompt="Hello world",
        )
        assert resp.sanitized_prompt == "Hello world"


class TestOutputSchemas:
    def test_scan_output_request(self):
        req = ScanOutputRequest(
            prompt="What is AI?",
            output="AI is artificial intelligence.",
        )
        assert req.prompt == "What is AI?"
        assert req.output == "AI is artificial intelligence."

    def test_analyze_output_response(self):
        resp = AnalyzeOutputResponse(
            is_valid=True,
            scanners={"Bias": 0.02},
            sanitized_output="Safe output",
        )
        assert resp.sanitized_output == "Safe output"
        assert resp.is_valid is True
