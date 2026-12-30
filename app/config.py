import os
import sys


def _flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes")


REDMINE_URL = os.environ.get("REDMINE_URL", "").strip().rstrip("/")
REDMINE_API_KEY = os.environ.get("REDMINE_API_KEY", "").strip()
# Blocks every request that is not a GET.
READ_ONLY = _flag("REDMINE_MCP_READ_ONLY")
ALLOW_HTTP = _flag("REDMINE_ALLOW_HTTP")
ALLOW_NO_AUTH = _flag("MCP_ALLOW_NO_AUTH")


def _number(name: str, default: int) -> int:
    value = os.environ.get(name, "").strip()
    return int(value) if value.isdecimal() else default


# Loop protection, per minute. 0 = no limit.
RATE_LIMIT = _number("MCP_RATE_LIMIT", 120)
REPEAT_LIMIT = _number("MCP_REPEAT_LIMIT", 5)


def _stop(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)


def validate():
    missing = [name for name, val in [("REDMINE_URL", REDMINE_URL), ("REDMINE_API_KEY", REDMINE_API_KEY)] if not val]
    if missing:
        _stop(f"Required environment variable(s) not set: {', '.join(missing)}")
    # A key with other characters can appear in an error text of the HTTP library.
    if not all(33 <= ord(c) <= 126 for c in REDMINE_API_KEY):
        _stop("REDMINE_API_KEY has characters that are not permitted. The value is not shown.")
    if not REDMINE_URL.startswith("https://") and not ALLOW_HTTP:
        _stop("REDMINE_URL must start with https://. Set REDMINE_ALLOW_HTTP=true to send the key without TLS.")
