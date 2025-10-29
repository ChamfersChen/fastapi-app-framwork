import jwt
from fastapi import FastAPI, HTTPException, Request
from jwt import PyJWTError
from starlette.middleware.base import BaseHTTPMiddleware

from src.core.config import config

SECRET_KEY = config.passport.secret_key
ALGORITHM = config.passport.algorithm


# 自定义中间件
class TokenMiddleware(BaseHTTPMiddleware):

    def __init__(self, app: FastAPI, whitelist_paths: list[str] = None):
        super().__init__(app)
        self.whitelist_paths = whitelist_paths or []

    async def dispatch(self, request: Request, call_next):
        # 可以跳过某些公开路径
        if request.url.path in self.whitelist_paths:
            return await call_next(request)

        # 获取 token
        auth_header = request.headers.get("Authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="Missing or invalid token")

        token = auth_header.split(" ")[1]

        # 验证 token
        try:
            payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
            # 将用户信息存到 request.state，路由里可用
            request.state.account_id = payload.get("account_id")
        except PyJWTError:
            raise HTTPException(status_code=401, detail="Invalid token")

        response = await call_next(request)
        return response
