import json
import sys
import time
from datetime import datetime, timezone
from urllib.parse import quote, urlsplit, urlunsplit

from .models import ClientError


def safe_url(url, key):
    parts = urlsplit(url)
    # Never log credentials, query parameters, or fragments.
    host = parts.hostname or ""
    if ":" in host:
        host = f"[{host}]"
    if parts.port:
        host += f":{parts.port}"
    result = urlunsplit((parts.scheme, host, parts.path, "", ""))
    for secret in (quote(key, safe=""), key):
        if secret:
            result = result.replace(secret, "[REDACTED]")
    return result


def write_log(record, log_file=None):
    line = json.dumps(record, ensure_ascii=False)
    print(line, file=sys.stderr)
    if log_file is not None:
        try:
            print(line, file=log_file, flush=True)
        except OSError:
            raise ClientError("日志文件写入失败。") from None


def log_attempt(method, address, status, started, attempt, event, log_file=None):
    write_log({
        "time": datetime.now(timezone.utc).isoformat(),
        "method": method, "url": address, "status_code": status,
        "elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
        "attempt": attempt, "event": event,
    }, log_file)
