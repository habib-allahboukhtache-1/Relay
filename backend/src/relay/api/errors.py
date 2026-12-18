from fastapi import Request, status
from fastapi.responses import JSONResponse


async def problem_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    request_id = getattr(request.state, "request_id", "unknown")
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    title = "Internal Server Error"
    detail = "An unexpected error occurred."

    if hasattr(exc, "status_code"):
        status_code = exc.status_code
    if hasattr(exc, "detail"):
        detail = exc.detail

    problem = {
        "type": f"https://httpstatuses.com/{status_code}",
        "title": title,
        "status": status_code,
        "detail": detail,
        "instance": request.url.path,
        "request_id": request_id,
    }

    return JSONResponse(
        status_code=status_code,
        content=problem,
        media_type="application/problem+json",
    )
