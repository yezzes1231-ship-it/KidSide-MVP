import json
import os
import httpx

from .qwen_transcribe import HERE

BASE = "https://api.deepseek.com/v1/"
MODEL = "deepseek-flash"


def read_key():
    key = os.getenv("DEEPSEEK_API_KEY","").strip()
    if not key:
        config = HERE.parents[1] / ".env.local"
        if config.is_file():
            for line in config.read_text(encoding="utf-8-sig").splitlines():
                name,_,value = line.partition("=")
                if name.strip()=="DEEPSEEK_API_KEY":
                    key=value.strip().strip("'\"")
                    break
    if not key or not key.isascii() or any(c.isspace() for c in key):
        raise ValueError("请检查 DEEPSEEK_API_KEY。")
    return key


class ServiceError(RuntimeError):
    pass


async def post(client, route, data):
    try:
        reply = await client.post(route,json=data)
    except httpx.HTTPError as error:
        raise ServiceError(type(error).__name__) from error
    if not reply.is_success:
        msg = {401:"密钥无效",402:"余额不足",403:"无权限",404:"未找到资源",429:"请求受限"}
        raise ServiceError(f"{route} HTTP {reply.status_code} {msg.get(reply.status_code,'请求失败')}")
    return reply.json()


async def chat(client,prompt,data):
    result = await post(client,"chat/completions",{
        "model":MODEL,"thinking":{"type":"disabled"},"response_format":{"type":"json_object"},
        "max_tokens":1600,"temperature":0,"messages":[{"role":"system","content":prompt},
        {"role":"user","content":json.dumps(data,ensure_ascii=False)}]})
    return json.loads(result["choices"][0]["message"]["content"])
