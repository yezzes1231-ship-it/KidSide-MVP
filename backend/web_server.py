"""本地 Web 服务器入口。

在用户自己的电脑上运行（默认 127.0.0.1:8787），把 POST 请求交给 LocalApi 处理，
供本地页面使用。模型密钥由 Pi 引擎从环境变量或项目根目录的 .env.local 读取。
"""
import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .local_api import LocalApi

api = LocalApi()

app = FastAPI()


@app.get('/api/health')
async def health():
    return {'service': 'kidside', 'analyzer': 'pi'}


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
