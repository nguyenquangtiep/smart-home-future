from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

router = APIRouter(tags=["health"])


@router.get("/health")
def health(request: Request) -> JSONResponse:
    """Liveness for the platform. "standby" (200) lets a new instance take over before it holds
    the database; "failed" (503) keeps the previous instance in service."""
    state = request.app.state
    if getattr(state, "startup_error", None):
        return JSONResponse({"status": "failed"}, status_code=503)
    status = "ok" if getattr(state, "ready", True) else "standby"
    return JSONResponse({"status": status})
