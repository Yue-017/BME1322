"""DeepSeek JSON requests for the public admissions evidence workflow."""

import json
import os
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def configured():
    return bool(os.getenv("DEEPSEEK_API_KEY", "").strip())


def request_json(system_prompt, context):
    key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not key:
        raise RuntimeError("请在服务器进程设置 DEEPSEEK_API_KEY。")
    payload = {
        "model": os.getenv("COMPASS_DEEPSEEK_MODEL", "deepseek-flash"),
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
        ],
        "thinking": {"type": "disabled"},
        "temperature": 0,
        "max_tokens": 5500,
        "response_format": {"type": "json_object"},
    }
    request = Request(
        "https://api.deepseek.com/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
    )
    for _ in range(2):
        try:
            with urlopen(request, timeout=45) as response:
                choice = json.load(response)["choices"][0]
                content = choice["message"]["content"]
                if choice.get("finish_reason") == "stop" and isinstance(content, str) and content.strip():
                    result = json.loads(content, parse_constant=lambda value: None)
                    if isinstance(result, dict):
                        return result
        except HTTPError as error:
            raise RuntimeError(f"DeepSeek 请求失败（HTTP {error.code}）。") from None
        except (URLError, OSError, HTTPException):
            raise RuntimeError("无法连接 DeepSeek，请检查网络后重试。") from None
        except (ValueError, KeyError, TypeError, IndexError):
            pass
    raise RuntimeError("DeepSeek 未返回完整的 JSON，请重试。")
