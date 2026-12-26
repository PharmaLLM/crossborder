"""
统一错误处理中间件

捕获所有未处理的异常，返回标准化的错误响应。
"""
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from loguru import logger

try:
    from anyio import EndOfStream
except ImportError:
    EndOfStream = None  # type: ignore[assignment,misc]


class ErrorHandlerMiddleware(BaseHTTPMiddleware):
    """统一错误处理中间件"""

    async def dispatch(self, request: Request, call_next):
        try:
            return await call_next(request)
        except ValueError as e:
            logger.warning(f"ValueError in {request.method} {request.url.path}: {e}")
            return JSONResponse(
                status_code=400,
                content={
                    "error": "invalid_request",
                    "message": str(e),
                    "path": request.url.path,
                }
            )
        except PermissionError as e:
            logger.warning(f"PermissionError in {request.method} {request.url.path}: {e}")
            return JSONResponse(
                status_code=403,
                content={
                    "error": "forbidden",
                    "message": str(e),
                    "path": request.url.path,
                }
            )
        except KeyError as e:
            logger.error(f"KeyError in {request.method} {request.url.path}: {e}")
            return JSONResponse(
                status_code=404,
                content={
                    "error": "not_found",
                    "message": f"Resource not found: {e}",
                    "path": request.url.path,
                }
            )
        except Exception as e:
            # 客户端断开连接导致的 EndOfStream，静默忽略
            if (EndOfStream and isinstance(e, EndOfStream)) or type(e).__name__ == "EndOfStream":
                logger.debug(f"Client disconnected: {request.method} {request.url.path}")
                raise
            logger.exception(f"Unhandled error in {request.method} {request.url.path}")
            return JSONResponse(
                status_code=500,
                content={
                    "error": "internal_server_error",
                    "message": "An unexpected error occurred",
                    "path": request.url.path,
                }
            )
