"""Command-line JSON API client. See README.apiclient.md for usage."""

import argparse
import json
import math
import os
from pathlib import Path
import sys
import time
from datetime import datetime, timezone
from urllib.parse import quote, urlsplit, urlunsplit

import requests
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, ValidationError


class ApiResponse(BaseModel):
    """Adapt this contract to the API being called."""

    model_config = ConfigDict(strict=True, extra="allow")
    data: dict | list
    message: str | None = None


class ClientError(Exception):
    pass


class ChatMessage(BaseModel):
    model_config = ConfigDict(strict=True)
    role: str
    content: str | None


class ChatChoice(BaseModel):
    model_config = ConfigDict(strict=True)
    index: int
    message: ChatMessage


class ChatResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="allow")
    id: str
    choices: list[ChatChoice]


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


def positive_timeout(value):
    try:
        result = float(value)
        if result > 0 and math.isfinite(result):
            return result
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("超时必须为有限的正数")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("method", choices=["GET", "POST"])
    parser.add_argument("--data", help="POST 的 JSON 请求体")
    parser.add_argument("--prompt", help="聊天提示词（默认：你好；不能与 --data 同时使用）")
    parser.add_argument("--model", help="覆盖 MODEL_NAME 中的模型名")
    parser.add_argument("--log-file", type=Path,
                        default=Path(__file__).parent / "logs" / "apiclient.jsonl",
                        help="追加保存 JSON 日志的路径（默认：脚本目录/logs/apiclient.jsonl）")
    parser.add_argument("--connect-timeout", type=positive_timeout, default=5.0)
    parser.add_argument("--read-timeout", type=positive_timeout, default=30.0)
    args = parser.parse_args(argv)
    load_dotenv(Path(__file__).with_name(".env"), override=False)
    log_file = None
    try:
        try:
            args.log_file.parent.mkdir(parents=True, exist_ok=True)
            log_file = args.log_file.open("a", encoding="utf-8")
        except OSError:
            raise ClientError("无法创建或打开日志文件，请检查路径和写入权限。") from None
        url = os.getenv("API_URL", "").strip()
        model_mode = not url
        if model_mode:
            base_url = os.getenv("MODEL_BASE_URL", "").strip().rstrip("/")
            if base_url:
                url = base_url + ("/models" if args.method == "GET" else "/chat/completions")
        key = os.getenv("MODEL_API_KEY" if model_mode else "API_KEY", "").strip()
        if not url or not key:
            raise ClientError("请配置 MODEL_BASE_URL、MODEL_API_KEY，或 API_URL、API_KEY。")
        try:
            parts = urlsplit(url)
            valid = (parts.scheme in ("http", "https") and parts.hostname
                     and not parts.username and not parts.password)
            _ = parts.port
        except ValueError:
            valid = False
        if not valid:
            raise ClientError("API_URL 必须是无内嵌用户名/密码的 HTTP(S) 地址。")
        if args.method == "GET" and any(v is not None for v in (args.data, args.prompt, args.model)):
            raise ClientError("--data、--prompt、--model 仅支持 POST。")
        if args.prompt is not None and args.data is not None:
            raise ClientError("--prompt 与 --data 不能同时使用。")
        if not model_mode and (args.prompt is not None or args.model is not None):
            raise ClientError("--prompt、--model 需要使用 MODEL_BASE_URL 配置。")
        try:
            payload = json.loads(args.data) if args.data is not None else None
        except ValueError:
            raise ClientError("--data 必须是合法 JSON。") from None
        response_model = ApiResponse
        if model_mode and args.method == "POST":
            if args.data is None:
                payload = {"messages": [{"role": "user", "content": args.prompt or "你好"}]}
            if not isinstance(payload, dict):
                raise ClientError("聊天请求体必须是 JSON 对象。")
            model = args.model or payload.get("model") or os.getenv("MODEL_NAME", "").strip()
            if not isinstance(model, str) or not model.strip():
                raise ClientError("请配置 MODEL_NAME 或使用 --model 指定模型。")
            payload["model"] = model
            if payload.get("stream", False) is not False:
                raise ClientError("当前仅支持非流式响应，请设置 stream 为 false。")
            payload["stream"] = False
            response_model = ChatResponse
        request_api(url, key, args.method, payload,
                    args.connect_timeout, args.read_timeout, response_model=response_model,
                    log_file=log_file)
        # Response bodies can echo credentials, so only print a success marker.
        print(json.dumps({"ok": True}))
        return 0
    except ClientError as exc:
        record = {"time": datetime.now(timezone.utc).isoformat(),
                  "method": args.method, "event": "error", "error": str(exc)}
        try:
            write_log(record, log_file)
        except ClientError:
            print(json.dumps({"error": "日志文件写入失败。"}, ensure_ascii=False), file=sys.stderr)
        return 1
    finally:
        if log_file is not None:
            try:
                log_file.close()
            except OSError:
                print(json.dumps({"error": "关闭日志文件失败。"}, ensure_ascii=False), file=sys.stderr)
                return 1


if __name__ == "__main__":
    sys.exit(main())
