"""PDF in, validated structured data out.

    PDF ──base64──▶ Claude (vision + text layer) ──structured output──▶ DocumentExtraction (Pydantic)

Claude receives each PDF page twice: as an image AND as extracted text. That's why it
can read scanned documents (Phase 3) as well as born-digital ones.
"""

import base64
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import anthropic
from loguru import logger
from pydantic import ValidationError

from src.config import CLAUDE_MODEL, MAX_OUTPUT_TOKENS
from src.extraction.prompts import SYSTEM_PROMPT, USER_PROMPT
from src.schemas import DocumentExtraction


@dataclass
class ExtractionResult:
    file: str
    extraction: DocumentExtraction | None
    stop_reason: str | None
    input_tokens: int = 0
    output_tokens: int = 0
    latency_s: float = 0.0
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.extraction is not None and self.error is None


@lru_cache
def get_client() -> anthropic.Anthropic:
    return anthropic.Anthropic()


def pdf_block(path: Path) -> dict:
    data = base64.standard_b64encode(path.read_bytes()).decode("utf-8")
    return {
        "type": "document",
        "source": {"type": "base64", "media_type": "application/pdf", "data": data},
    }


def extract_document(path: Path) -> ExtractionResult:
    start = time.perf_counter()
    try:
        response = get_client().messages.parse(
            model=CLAUDE_MODEL,
            max_tokens=MAX_OUTPUT_TOKENS,
            system=SYSTEM_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": [pdf_block(path), {"type": "text", "text": USER_PROMPT}],
                }
            ],
            output_format=DocumentExtraction,  # the API enforces this schema; parse() validates it
        )
    except anthropic.APIError as e:
        logger.error(f"{path.name}: API error: {e}")
        return ExtractionResult(
            path.name, None, None, latency_s=time.perf_counter() - start, error=str(e)
        )
    except ValidationError as e:
        # parse() raises if the JSON is incomplete, which happens when the output is cut off at max_tokens
        logger.warning(
            f"{path.name}: output could not be parsed (likely hit max_tokens): {e.errors()[0]['msg']}"
        )
        return ExtractionResult(
            path.name,
            None,
            "max_tokens?",
            latency_s=time.perf_counter() - start,
            error="Output was cut off or invalid; try a higher MAX_OUTPUT_TOKENS",
        )

    result = ExtractionResult(
        file=path.name,
        extraction=response.parsed_output,
        stop_reason=response.stop_reason,
        input_tokens=response.usage.input_tokens,
        output_tokens=response.usage.output_tokens,
        latency_s=time.perf_counter() - start,
    )
    # A schema can only be guaranteed if the model finished: running out of tokens cuts the JSON off.
    if response.stop_reason == "max_tokens":
        result.error = "Output hit max_tokens; increase MAX_OUTPUT_TOKENS"
    elif response.stop_reason == "refusal":
        result.error = "Model declined to process this document"
    elif result.extraction is None:
        result.error = f"No parsed output (stop_reason={response.stop_reason})"
    if result.error:
        logger.warning(f"{path.name}: {result.error}")
    return result
