import logging
import uuid

from fastapi import Request, Response

from app.core.logging import request_id_ctx

logger = logging.getLogger("markethub.http")

async def request_id_middleware(request: Request, call_next) -> Response:
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    token = request_id_ctx.set(request_id)
    request.state.request_id = request_id
    try:
        logger.info("%s %s", request.method, request.url.path)
        response = await call_next(request)
    finally:
        request_id_ctx.reset(token)
        
    response.headers["X-Request-ID"] = request_id
    return response