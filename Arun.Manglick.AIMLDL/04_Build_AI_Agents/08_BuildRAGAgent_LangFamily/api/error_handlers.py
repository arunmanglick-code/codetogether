from __future__ import annotations

import asyncio
import logging
import re

from fastapi import Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from api.schemas import ErrorResponse

logger = logging.getLogger(__name__)

_SENSITIVE_PATTERNS = [
    re.compile(r"(?:sk-|key-|api[_-]?key[=:]\s*)[A-Za-z0-9\-_]{10,}", re.IGNORECASE),
    re.compile(r"[A-Z]:\\[^\s]+", re.IGNORECASE),
    re.compile(r"/(?:home|usr|var|tmp|etc)/[^\s]+"),
]


def sanitize_error(exc: Exception) -> ErrorResponse:
    msg = str(exc)
    for pattern in _SENSITIVE_PATTERNS:
        msg = pattern.sub("[REDACTED]", msg)
    if len(msg) > 500:
        msg = msg[:500] + "..."
    return ErrorResponse(detail=msg)


async def validation_error_handler(_request: Request, exc: ValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=400,
        content=ErrorResponse(detail="Invalid request", error_type="validation_error").model_dump(),
    )


async def timeout_error_handler(_request: Request, exc: asyncio.TimeoutError) -> JSONResponse:
    return JSONResponse(
        status_code=504,
        content=ErrorResponse(detail="Request timed out", error_type="timeout").model_dump(),
    )


async def generic_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error in API request")
    sanitized = sanitize_error(exc)
    return JSONResponse(
        status_code=500,
        content=sanitized.model_dump(),
    )
