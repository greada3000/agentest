# agentest

Python API 命令行工具，支持 GET/POST、超时、指数退避重试、Pydantic 响应校验和脱敏 JSON 日志。

## 目录结构

```text
apiclient.py                 # 命令入口，兼容原来的运行方式
api_client/
  cli.py                     # 参数解析、环境配置、命令执行
  client.py                  # HTTP 请求、超时与重试
  models.py                  # 响应模型与业务异常
  logging_utils.py           # 结构化日志与地址脱敏
  __main__.py                # python -m api_client 入口
tests/                       # mock 测试，不调用真实 API
examples/                    # 学习示例
docs/apiclient.md            # 详细使用说明
pyproject.toml               # pytest 配置
requirements-apiclient.txt   # 依赖
.env.example                # 环境变量模板
.env                        # 本地密钥配置，不提交
logs/                       # 运行日志，不提交
```

## 使用

在项目根目录安装依赖；首次使用可将 `.env.example` 复制为 `.env` 并填写配置。已有 `.env` 无需更改。

```powershell
python -m pip install -r requirements-apiclient.txt
python apiclient.py POST --prompt "你好"
python -m api_client GET
python -m pytest -q
```

默认读取项目根目录 `.env`，日志追加保存到 `logs/apiclient.jsonl`。`--log-file` 的相对路径以当前工作目录为基准。

详见 [API 工具说明](docs/apiclient.md)。学习示例使用 `python -m examples.main` 或 `python -m examples.hello_llm` 运行；前者演示异常处理，会主动抛出异常，后者调用真实接口，需要额外安装 `httpx` 和 `openai`。
