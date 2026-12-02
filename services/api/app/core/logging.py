import json
import logging
from collections.abc import Awaitable, Callable
from time import perf_counter
from uuid import uuid4

from fastapi import Request, Response
from fastapi.responses import JSONResponse

logger = logging.getLogger("api.requests")
logger.setLevel(logging.INFO)
logger.addHandler(logging.StreamHandler())


class SafeServerErrors(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        return record.exc_info is None


logging.getLogger("uvicorn.error").addFilter(SafeServerErrors())


async def log_request(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    request_id = uuid4().hex
    request.state.request_id = request_id
    request.state.started_at = perf_counter()
    response = await call_next(request)
    return record_response(request, response)


def record_response(
    request: Request, response: Response, error_class: str | None = None
) -> Response:
    request_id = request.state.request_id
    duration_ms = (perf_counter() - request.state.started_at) * 1000
    response.headers["X-Request-ID"] = request_id
    response.headers.setdefault("Cache-Control", "private, no-store")
    logger.log(
        logging.ERROR if response.status_code >= 500 else logging.INFO,
        json.dumps(
            {
                "event": "request",
                "request_id": request_id,
                "method": request.method,
                "status": response.status_code,
                "duration_ms": round(duration_ms, 2),
                **({"error_class": error_class} if error_class else {}),
            }
        ),
    )
    return response


async def unexpected_error(request: Request, error: Exception) -> Response:
    response = JSONResponse(
        {"detail": "Internal server error", "request_id": request.state.request_id},
        status_code=500,
    )
    return record_response(request, response, type(error).__name__)
