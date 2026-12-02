import httpx
from fastapi import HTTPException

from app.core.config import Settings


def worker_headers(config: Settings) -> dict[str, str]:
    if config.inference_service_token is None:
        raise HTTPException(503, "Inference service is not configured.")
    return {"X-Service-Token": config.inference_service_token.get_secret_value()}


async def call_worker(
    config: Settings,
    path: str,
    *,
    method: str = "POST",
    content: bytes | None = None,
    payload: dict | None = None,
) -> httpx.Response:
    headers = worker_headers(config)
    try:
        async with httpx.AsyncClient(
            base_url=config.inference_url, timeout=30, trust_env=False
        ) as client:
            response = await client.request(
                method, path, headers=headers, content=content, json=payload
            )
    except httpx.HTTPError:
        raise HTTPException(503, "Inference service is unavailable.") from None
    if response.status_code == 422:
        raise HTTPException(
            422,
            "Sample rejected. Check the source or use a sharp image with one clearly visible face.",
        )
    if not response.is_success:
        raise HTTPException(503, "Inference service could not complete this request.")
    return response
