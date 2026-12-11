"""Command-line JSON API client. See docs/apiclient.md for usage."""

import argparse
import json
import math
import os
from pathlib import Path
import sys
from datetime import datetime, timezone
from urllib.parse import urlsplit

from dotenv import load_dotenv

from .client import request_api
from .logging_utils import write_log
from .models import ApiResponse, ChatResponse, ClientError

PROJECT_ROOT = Path(__file__).resolve().parent.parent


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
                        default=PROJECT_ROOT / "logs" / "apiclient.jsonl",
                        help="追加保存 JSON 日志的路径（默认：项目根目录/logs/apiclient.jsonl）")
    parser.add_argument("--connect-timeout", type=positive_timeout, default=5.0)
    parser.add_argument("--read-timeout", type=positive_timeout, default=30.0)
    args = parser.parse_args(argv)
    load_dotenv(PROJECT_ROOT / ".env", override=False)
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
