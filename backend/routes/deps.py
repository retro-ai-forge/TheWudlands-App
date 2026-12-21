"""What every signed-in route depends on: the address of the request's session.
"""

from typing import Optional

from fastapi import Depends, Header, HTTPException, Request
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


async def get_editor_address(
    address: str = Depends(get_current_address),
    expected: Optional[str] = Header(None, alias="X-Wudlands-Account"),
) -> str:
    """The logged-in account, for what the story editor does with its own
    stories. The editor names the account whose stories it shows; when another
    one logged in meanwhile (in another tab: they share the login), nothing of
    the first is read or written as the second's (412)."""
    if expected and expected != address:
        raise HTTPException(
            status_code=412,
            detail="Another account is logged in now. Reload the editor to see its stories; "
            "this one stays in this browser for the account it belongs to",
        )
    return address


async def _mark_active_quietly(address: str, force: bool = False) -> None:
    """The online count is best effort: never fail a request over it."""
    try:
        await mark_active(address, force=force)
    except Exception as e:
        print(f"[active-players] mark_active failed for {address}: {type(e).__name__}: {e}")
