"""本地 Web 服务器入口。

在用户自己的电脑上运行（默认 127.0.0.1:8787），从 .env.local 读取模型密钥，
把 POST 请求交给 LocalApi 处理，供本地页面使用。
"""
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .local_api import LocalApi

# 项目根目录（backend 的上一级），用于读取 .env.local
ROOT = Path(__file__).resolve().parent.parent


def read_key():
    """读取百炼 API Key：优先环境变量，其次项目根目录下的 .env.local。"""
    key = os.environ.get('DASHSCOPE_API_KEY')
    if key:
        return key
    env_file = ROOT / '.env.local'
    if env_file.exists():
        for line in env_file.read_text(encoding='utf-8').splitlines():
            line = line.strip()
            if line.startswith('DASHSCOPE_API_KEY='):
                value = line.split('=', 1)[1].strip()
                if value:
                    return value
    return ''


api = LocalApi(read_key)

app = FastAPI()


@app.get('/api/health')
async def health():
    return {'service': 'kidside', 'analyzer': os.getenv('KIDSIDE_ANALYZER','pi')}


@app.api_route('/{path:path}', methods=['POST'])
async def handle(request: Request):
    """本地服务的统一入口：把请求交给 LocalApi，未命中则返回 404。"""
    result = await api.dispatch(request)
    if result is None:
        return JSONResponse({}, status_code=404)
    return result


if __name__ == '__main__':
    import uvicorn
    uvicorn.run(app, host='127.0.0.1', port=int(os.environ.get('PORT', '8787')), log_level='info')
