"""Bound memory use while reading webhook request bodies."""

from __future__ import annotations

from collections.abc import AsyncIterable

MAX_WEBHOOK_BODY_BYTES = 1024 * 1024


class RequestBodyTooLarge(ValueError):
    """Raised when a streamed request body exceeds its configured byte limit."""


async def read_bounded_body(chunks: AsyncIterable[bytes], limit: int) -> bytes:
    """Read byte chunks up to a fixed limit without buffering an oversized request."""
    if type(limit) is not int or limit < 0:
        raise ValueError("body byte limit must be a non-negative integer")
    body = bytearray()
    async for chunk in chunks:
        if not isinstance(chunk, bytes):
            raise ValueError("request body stream must yield bytes")
        if len(chunk) > limit - len(body):
            raise RequestBodyTooLarge(f"request body exceeds the {limit}-byte limit")
        body.extend(chunk)
    return bytes(body)
