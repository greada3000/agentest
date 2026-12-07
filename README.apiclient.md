# API 命令行工具

安装：`python -m pip install -r requirements-apiclient.txt`

读取脚本同目录的 `.env`，已有环境变量优先。当前配置使用 MODEL_BASE_URL、MODEL_API_KEY 和 MODEL_NAME。POST 自动拼接 `/chat/completions`，GET 自动拼接 `/models`；鉴权为 Bearer。也支持 API_URL、API_KEY 通用接口配置，设置 API_URL 时优先使用这组配置。

```powershell
python apiclient.py GET --connect-timeout 5 --read-timeout 30
python apiclient.py POST --prompt '你好'
python apiclient.py POST --model your-model --prompt '介绍一下 Python'
python apiclient.py POST --data '{"messages":[{"role":"user","content":"你好"}],"temperature":1}'
python -m pytest -q test_apiclient.py
```

聊天 POST 默认提示词为“你好”，自动填入模型和 `stream: false`，仅支持非流式响应。ChatResponse 校验 id、choices 及其中的 index、message.role、message.content。GET 或通用接口使用 ApiResponse：`{"data":{"id":1},"message":"ok"}` 或 `{"data":[]}`。成功退出码 0，失败为 1，参数错误为 2。

超时、429、502、503 最多额外重试 3 次，间隔 1、2、4 秒；其他 HTTP 或网络错误立即退出。禁止自动重定向。POST 重试可能重复执行操作，请使用支持幂等操作的接口。超时分别用于连接和读取，并非整个请求的总时限。

每次请求向 stderr 打印 JSON 日志（UTC 时间、方法、脱敏地址、状态码、耗时、尝试次数）；超时时状态码为 null。地址省略查询参数和片段，密钥替换为 [REDACTED]。不输出请求头、请求体、响应体或底层异常文本。成功时 stdout 仅输出 `{"ok": true}`，避免服务器回显密钥导致泄漏。

日志同时以 UTF-8 JSON Lines 格式追加保存至脚本目录的 `logs/apiclient.jsonl`，每行一条记录，多次运行保留已有日志。错误也会保存。目录不存在时自动创建；日志文件无法打开或写入时退出并报错。

可指定路径（相对路径以当前工作目录为基准）：

```powershell
python apiclient.py POST --prompt '你好' --log-file logs/chat.jsonl
```
