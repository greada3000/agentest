import json

import pytest
import requests
from dotenv import load_dotenv

from api_client import client, cli, models


@pytest.fixture(autouse=True)
def isolate_default_log(monkeypatch, tmp_path):
    # Keep tests from writing to the user's real log file.
    monkeypatch.setattr(cli, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(cli, "load_dotenv", lambda *a, **kw: None)


def response(status=200, body=None):
    result = requests.Response()
    result.status_code = status
    result._content = json.dumps(body if body is not None else {"data": {}}).encode()
    result._content_consumed = True
    return result


def setup_mock(monkeypatch, outcomes):
    calls, sleeps = [], []
    outcomes = iter(outcomes)

    def send(*args, **kwargs):
        calls.append((args, kwargs))
        result = next(outcomes)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(client.requests, "request", send)
    monkeypatch.setattr(client.time, "sleep", sleeps.append)
    return calls, sleeps


@pytest.mark.parametrize("failure", [429, 502, 503, "timeout"])
def test_retry_recovery(monkeypatch, failure):
    first = requests.Timeout("secret") if failure == "timeout" else response(failure)
    calls, sleeps = setup_mock(monkeypatch, [first, response()])
    assert client.request_api("https://example.com", "secret").data == {}
    assert len(calls) == 2
    assert sleeps == [1]


def test_exhausted(monkeypatch):
    calls, sleeps = setup_mock(monkeypatch, [response(429) for _ in range(4)])
    with pytest.raises(client.ClientError, match="3 次重试"):
        client.request_api("https://example.com", "secret")
    assert len(calls) == 4
    assert sleeps == [1, 2, 4]


@pytest.mark.parametrize("status", [301, 400, 401, 404, 500])
def test_no_retry(monkeypatch, status):
    calls, sleeps = setup_mock(monkeypatch, [response(status)])
    with pytest.raises(client.ClientError, match=str(status)):
        client.request_api("https://example.com", "secret")
    assert len(calls) == 1
    assert not sleeps


@pytest.mark.parametrize("body", [{}, {"data": "invalid"}, {"data": [], "message": 42}])
def test_invalid_schema(monkeypatch, body):
    calls, sleeps = setup_mock(monkeypatch, [response(body=body)])
    with pytest.raises(client.ClientError, match="结构"):
        client.request_api("https://example.com", "secret")
    assert len(calls) == 1 and not sleeps


def test_post_timeout_and_log_secrecy(monkeypatch, capsys):
    calls, _ = setup_mock(monkeypatch, [response(body={"data": {"echo": "secret"}})])
    monkeypatch.setenv("API_URL", "https://example.com/secret?token=secret")
    monkeypatch.setenv("API_KEY", "secret")
    assert cli.main(["POST", "--data", '{"x":1}', "--connect-timeout", "2", "--read-timeout", "7"]) == 0
    output = capsys.readouterr()
    assert "secret" not in output.out + output.err
    log = json.loads(output.err)
    assert log["method"] == "POST" and log["status_code"] == 200
    assert log["elapsed_ms"] >= 0 and log["time"]
    kwargs = calls[0][1]
    assert kwargs["timeout"] == (2, 7)
    assert kwargs["json"] == {"x": 1}
    assert kwargs["headers"]["Authorization"] == "Bearer secret"
    assert kwargs["allow_redirects"] is False


def test_network_error_is_sanitized(monkeypatch, capsys):
    calls, sleeps = setup_mock(monkeypatch, [requests.ConnectionError("secret")])
    monkeypatch.setenv("API_URL", "https://example.com")
    monkeypatch.setenv("API_KEY", "secret")
    assert cli.main(["GET"]) == 1
    assert "secret" not in capsys.readouterr().err
    assert len(calls) == 1 and not sleeps


def test_invalid_json(monkeypatch):
    result = response()
    result._content = b"not-json"
    calls, sleeps = setup_mock(monkeypatch, [result])
    with pytest.raises(client.ClientError):
        client.request_api("https://example.com", "secret")
    assert len(calls) == 1 and not sleeps


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_model_configuration(monkeypatch, capsys, method):
    monkeypatch.setattr(cli, "load_dotenv", lambda *a, **kw: None)
    monkeypatch.delenv("API_URL", raising=False)
    monkeypatch.setenv("MODEL_BASE_URL", "https://example.com/v4/")
    monkeypatch.setenv("MODEL_API_KEY", "model-secret")
    monkeypatch.setenv("MODEL_NAME", "test-model")
    body = {"id": "reply-1", "choices": [{"index": 0, "message": {"role": "assistant", "content": "model-secret"}}]}
    calls, _ = setup_mock(monkeypatch, [response(body=body if method == "POST" else {"data": []})])
    args = [method, "--prompt", "hello"] if method == "POST" else [method]
    assert cli.main(args) == 0
    assert calls[0][0][1] == "https://example.com/v4/" + ("models" if method == "GET" else "chat/completions")
    if method == "POST":
        assert calls[0][1]["json"] == {"model": "test-model", "messages": [{"role": "user", "content": "hello"}], "stream": False}
    output = capsys.readouterr()
    assert "model-secret" not in output.out + output.err


def test_chat_response_contract():
    with pytest.raises(client.ValidationError):
        models.ChatResponse.model_validate({"data": {}})


def test_log_file_appends_retries_and_errors(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "load_dotenv", lambda *a, **kw: None)
    monkeypatch.setenv("API_URL", "https://example.com/secret?key=secret")
    monkeypatch.setenv("API_KEY", "secret")
    calls, sleeps = setup_mock(monkeypatch, [response(429), response(), response(401)])
    path = tmp_path / "nested" / "requests.jsonl"
    args = ["GET", "--log-file", str(path)]
    assert cli.main(args) == 0
    assert cli.main(args) == 1
    content = path.read_text(encoding="utf-8")
    records = [json.loads(line) for line in content.splitlines()]
    assert [r.get("status_code") for r in records] == [429, 200, 401, None]
    assert records[-1]["event"] == "error"
    assert sleeps == [1] and len(calls) == 3
    assert "secret" not in content
    assert "?" not in records[0]["url"]
    assert capsys.readouterr().err == content


def test_log_file_open_failure_prevents_request(monkeypatch, tmp_path, capsys):
    calls, _ = setup_mock(monkeypatch, [])
    directory = tmp_path / "directory"
    directory.mkdir()
    assert cli.main(["GET", "--log-file", str(directory)]) == 1
    assert not calls
    assert "Traceback" not in capsys.readouterr().err


def test_log_write_failure_is_safe(monkeypatch, capsys):
    class BrokenFile:
        def write(self, text):
            raise OSError("secret")

    result = response()
    calls, _ = setup_mock(monkeypatch, [result])
    closed = []
    monkeypatch.setattr(result, "close", lambda: closed.append(True))
    with pytest.raises(client.ClientError, match="日志文件写入失败"):
        client.request_api("https://example.com", "secret", log_file=BrokenFile())
    assert len(calls) == 1 and closed == [True]
    assert "secret" not in capsys.readouterr().err


def test_config_and_logs_resolve_from_project_root(monkeypatch, tmp_path):
    for name in ("API_URL", "API_KEY", "MODEL_BASE_URL", "MODEL_API_KEY", "MODEL_NAME"):
        monkeypatch.delenv(name, raising=False)
    # dotenv writes to os.environ, so register these keys for monkeypatch cleanup.
    monkeypatch.setenv("API_URL", "")
    monkeypatch.setenv("API_KEY", "")
    monkeypatch.delenv("API_URL")
    monkeypatch.delenv("API_KEY")
    (tmp_path / ".env").write_text("API_URL=https://example.com/api\nAPI_KEY=test-key\n", encoding="utf-8")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    monkeypatch.setattr(cli, "load_dotenv", load_dotenv)
    calls, _ = setup_mock(monkeypatch, [response()])
    assert cli.main(["GET"]) == 0
    assert calls[0][0][1] == "https://example.com/api"
    assert (tmp_path / "logs" / "apiclient.jsonl").is_file()
    assert not (elsewhere / "logs").exists()
