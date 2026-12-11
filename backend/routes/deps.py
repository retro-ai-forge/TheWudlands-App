"""What every signed-in route depends on: the address of the request's session.
"""

from fastapi import HTTPException, Request
from backend.auth import verify_session_token
from backend.active_players import mark_active


# Dependency: Extract and verify token from secure cookie
async def get_current_address(request: Request) -> str:
    """
    Extract and verify session token from secure cookie.

    Usage in route:
        @router.get("/protected")
        async def protected_route(address: str = Depends(get_current_address)):
            return {"message": f"Hello {address}"}

    Raises:
        HTTPException 401 if token is invalid or missing
    """
    token = request.cookies.get("session_token")

    if not token:
        raise HTTPException(status_code=401, detail="Missing session token")

    session = await verify_session_token(token)

    if not session:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    # Every authenticated request keeps the player counted as online
    # (throttled in mark_active, so this rarely touches the database).
    await _mark_active_quietly(session.address)

    return session.address


async def _mark_active_quietly(address: str, force: bool = False) -> None:
    """The online count is best effort: never fail a request over it."""
    try:
        await mark_active(address, force=force)
    except Exception as e:
        print(f"[active-players] mark_active failed for {address}: {type(e).__name__}: {e}")
