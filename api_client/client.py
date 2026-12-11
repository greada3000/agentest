import time

import requests
from pydantic import ValidationError

from .logging_utils import log_attempt, safe_url
from .models import ApiResponse, ClientError


def request_api(url, key, method="GET", payload=None,
                connect_timeout=5.0, read_timeout=30.0, response_model=ApiResponse,
                log_file=None):
    address = safe_url(url, key)
    headers = {"Authorization": f"Bearer {key}", "Accept": "application/json"}
    for attempt in range(1, 5):
        started = time.perf_counter()
        try:
            response = requests.request(
                method, url, headers=headers, json=payload,
                timeout=(connect_timeout, read_timeout), allow_redirects=False,
            )
        except requests.Timeout:
            log_attempt(method, address, None, started, attempt, "timeout", log_file)
            if attempt == 4:
                raise ClientError("请求超时，已用完 3 次重试。") from None
        except requests.RequestException:
            log_attempt(method, address, None, started, attempt, "network_error", log_file)
            raise ClientError("请求失败（非超时网络错误），未重试。") from None
        else:
            status = response.status_code
            try:
                log_attempt(method, address, status, started, attempt, "response", log_file)
                if status in (429, 502, 503):
                    if attempt == 4:
                        raise ClientError(f"HTTP {status}，已用完 3 次重试。")
                elif not 200 <= status < 300:
                    raise ClientError(f"HTTP {status}，请求失败，未重试。")
                else:
                    try:
                        return response_model.model_validate(response.json())
                    except (ValueError, ValidationError):
                        raise ClientError("响应不是合法 JSON 或不符合预期响应结构。") from None
            finally:
                response.close()
        time.sleep(2 ** (attempt - 1))
    raise AssertionError("unreachable")
