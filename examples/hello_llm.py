import os
from pathlib import Path
import httpx
from dotenv import load_dotenv
from openai import OpenAI

# 读取 .env 文件
load_dotenv(Path(__file__).resolve().parent.parent / ".env")
api_key = os.environ["MODEL_API_KEY"]
base_url = os.environ["MODEL_BASE_URL"]
model_id = os.environ["MODEL_NAME"]

# 智谱的 OpenAI 兼容地址
# client = OpenAI(
#     api_key=api_key,
#     base_url=base_url,
# )
#
# resp = client.chat.completions.create(
#     model=os.environ["MODEL_NAME"],
#     messages=[
#         {"role": "system", "content": "你是一个耐心的编程老师"},
#         {"role": "user", "content": "你好"},
#     ],
# )

resp = httpx.post(
    f"{base_url}/chat/completions",
    headers={
        "Authorization": f"Bearer {api_key}",  # --header
        # Content-Type 不用手写，json= 参数会自动设置
    },
    json={  # --data
        "model": model_id,
        "messages": [
            {"role": "system", "content": "你是编程助手，擅长写简洁高效的代码。"},
            {"role": "user", "content": "你好"},
        ],
        "stream": False,  # curl 里的 false 在 Python 里是 False（首字母大写）
        "temperature": 1,
    },
    timeout=30,
)
data = resp.json()   # httpx 响应要先解析成字典
print(data["choices"][0]["message"]["content"])
print("消耗 token:", data["usage"]["total_tokens"])
