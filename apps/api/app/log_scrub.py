"""Keep sensitive image data and credentials out of logs and error reports (TNC-14).

Redacts: data: URLs and long base64 runs (image bytes), signature/token query parameters of signed
URLs, bearer tokens, and "bytesBase64Encoded" payload fields. Installed on the root logger and every
existing handler at startup, so uvicorn access/error logs are covered too.
"""

import logging
import re

REDACTED = "[redacted]"

_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"data:[\w/+.-]+;base64,[A-Za-z0-9+/=]+"), f"data:{REDACTED}"),
    (re.compile(r'("bytesBase64Encoded"\s*:\s*")[^"]*(")'), rf"\1{REDACTED}\2"),
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+"), rf"\1{REDACTED}"),
    # Signed URL credentials (GCS, S3, Azure SAS, generic tokens).
    (
        re.compile(
            r"(?i)([?&](?:x-goog-signature|x-goog-credential|x-amz-signature|x-amz-credential|x-amz-security-token"
            r"|signature|sig|se|sp|token|access_token|key)=)[^&\s\"']+"
        ),
        rf"\1{REDACTED}",
    ),
    (re.compile(r"[A-Za-z0-9+/]{200,}={0,2}"), REDACTED),  # long base64 blobs
]


def scrub(text: str) -> str:
    for pattern, repl in _PATTERNS:
        text = pattern.sub(repl, text)
    return text


class ScrubFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        clean = scrub(message)
        if record.exc_info and not record.exc_text:
            record.exc_text = logging.Formatter().formatException(record.exc_info)
        if record.exc_text:
            record.exc_text = scrub(record.exc_text)
        if clean != message:
            record.msg, record.args = clean, ()
        return True


def install() -> None:
    f = ScrubFilter()
    loggers = [logging.getLogger(), *(logging.getLogger(n) for n in ("uvicorn", "uvicorn.access", "uvicorn.error"))]
    for logger in loggers:
        if not any(isinstance(x, ScrubFilter) for x in logger.filters):
            logger.addFilter(f)
        for handler in logger.handlers:
            if not any(isinstance(x, ScrubFilter) for x in handler.filters):
                handler.addFilter(f)
