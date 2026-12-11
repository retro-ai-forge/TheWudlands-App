"""Signing in with a wallet or a login key, and who is signed in.

- POST /api/auth/challenge - a challenge message to sign
- POST /api/auth/verify - check the signed message and start a session
- GET /api/auth/me - the signed-in player
- POST /api/auth/logout - end the session
- GET /api/auth/me/roles - reviewer / admin
- GET /api/auth/active-players/count - who is online
"""

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response, Depends
from pydantic import BaseModel, Field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional
import os
import secrets
import time
from backend.auth import (
    validate_auth_message,
    create_session,
    verify_session_token,
    clear_session,
    AuthenticationError,
)
from backend.active_players import count_online, remove_active_player
from backend import key_accounts
from backend.balances import log_login_balances
from backend import roles

from backend.routes.deps import _mark_active_quietly, get_current_address

router = APIRouter(prefix="/api/auth", tags=["authentication"])


# Challenge cache for replay protection
_challenge_cache: dict[str, float] = {}


CHALLENGE_EXPIRY = 5 * 60  # 5 minutes


# Must match MessageValidator.EXPECTED_DOMAIN in auth.py
DOMAIN = "thewudlands.eu"


SESSION_DURATION = "72 hours"  # Must match MessageValidator.EXPECTED_SESSION_DURATION


# Request/Response Models
class ChallengeRequest(BaseModel):
    """Request for authentication challenge."""
    address: str = Field(..., description="Polkadot SS58 address")


class ChallengeResponse(BaseModel):
    """Challenge response with message to sign."""
    message: str = Field(..., description="Message to sign with wallet")
    nonce: str = Field(..., description="Unique nonce for replay protection")


class SignedAuthMessageRequest(BaseModel):
    """Signed authentication message from client."""

    address: str = Field(..., description="Polkadot SS58 address")
    message: str = Field(..., description="Original message that was signed")
    signature: str = Field(..., description="Hex signature (0x-prefixed)")
    nonce: str = Field(..., description="Unique nonce from challenge")
    # Optional client metadata; not used during verification (the authoritative
    # timestamp lives inside the signed message itself).
    timestamp: Optional[int] = Field(None, description="Message timestamp (milliseconds)")
    sessionExpiresAt: Optional[int] = Field(None, description="Session expiry (milliseconds)")
    keyAccount: bool = Field(
        False,
        description="Signed with a login key made in the browser, not a wallet (backend.key_accounts)",
    )


class UserInfoResponse(BaseModel):
    """Current authenticated user info."""

    address: str = Field(..., description="Wallet address")
    keyAccount: Optional[Dict[str, Any]] = Field(
        None,
        description="For an account started with a login key: since, hasWallet, deleteAfterDaysAway "
        "(backend.key_accounts.key_account_info); null for a wallet account",
    )


class LogoutResponse(BaseModel):
    """Logout response."""

    message: str = Field(..., description="Confirmation message")


class ActivePlayerCountResponse(BaseModel):
    """Count of players online (an authenticated request in the last 15 minutes)."""

    count: int = Field(..., description="Number of players online")


# Routes
@router.post("/challenge", response_model=ChallengeResponse)
async def get_auth_challenge(payload: ChallengeRequest):
    """
    Generate an authentication challenge for the user to sign.
    
    This is the first step of the sign-in flow:
    1. Client requests a challenge for their wallet address
    2. Backend generates a unique message with nonce and timestamp
    3. Client signs this message with their wallet
    4. Client sends signature to /verify endpoint
    
    No blockchain transaction will be sent and no funds will be spent.
    This is an off-chain signature to prove wallet ownership.
    
    Args:
        payload: ChallengeRequest with wallet address
        
    Returns:
        ChallengeResponse with message to sign and nonce
    """
    # Accept any valid SS58 address regardless of network prefix. The frontend
    # encodes addresses in Polkadot format (prefix 0, starts with "1"), but
    # other prefixes (e.g. generic Substrate "5...") are equally valid.
    if not payload.address:
        raise HTTPException(status_code=400, detail="Invalid Polkadot address")
    try:
        from substrateinterface import Keypair as SubstrateKeypair

        SubstrateKeypair(ss58_address=payload.address)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid Polkadot address")
    
    # Clean up expired challenges
    now = time.time()
    expired = [n for n, ts in _challenge_cache.items() if now - ts > CHALLENGE_EXPIRY]
    for n in expired:
        del _challenge_cache[n]
    
    # Generate unique nonce
    nonce = secrets.token_hex(16)

    # Cache nonce for later verification
    _challenge_cache[nonce] = now

    # Build the message in the exact format the verifier expects
    # (see MessageValidator in auth.py). Timestamps are timezone-aware UTC
    # ISO-8601 so they compare cleanly against datetime.now(timezone.utc)
    # during verification.
    issued_at = datetime.now(timezone.utc)
    expires_at = issued_at + timedelta(minutes=5)

    message = (
        "The Wudlands — Sign in with your wallet.\n"
        "This is a free, off-chain signature to prove wallet ownership.\n"
        "No blockchain transaction will be sent and no funds will be spent.\n\n"
        f"Domain: {DOMAIN}\n"
        f"Wallet: {payload.address}\n"
        f"Nonce: {nonce}\n"
        f"Timestamp: {issued_at.isoformat()}\n"
        f"Session Duration: {SESSION_DURATION}\n"
        f"Expires: {expires_at.isoformat()}"
    )

    return ChallengeResponse(message=message, nonce=nonce)


@router.post("/verify")
async def verify_auth_signature(
    payload: SignedAuthMessageRequest,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
):
    """
    Verify signed authentication message and create session.

    Process:
    1. Validate message format and expiry
    2. Check nonce uniqueness (replay protection)
    3. Verify cryptographic signature
    4. Create session token
    5. Set secure HTTP cookie
    6. Return session data

    Args:
        payload: SignedAuthMessageRequest with message, signature, and metadata
        response: FastAPI Response object to set cookie

    Returns:
        Session data without token (token is in secure cookie)

    Raises:
        HTTPException 401: Verification failed (bad signature, expired message, etc.)
        HTTPException 500: Server error
    """
    try:
        # Step 1: Validate message and signature
        is_valid, error = await validate_auth_message(
            payload.address,
            payload.message,
            payload.signature,
        )

        if not is_valid:
            raise HTTPException(status_code=401, detail=error)

        # Login keys (backend.key_accounts): record a new key account, or that a
        # key account now signs with a wallet. A full daily quota refuses here,
        # before any session exists.
        outcome = await key_accounts.note_login(
            payload.address,
            key=payload.keyAccount,
            network=key_accounts.network_of(
                request.headers.get("x-forwarded-for"),
                request.client.host if request.client else None,
                skip_hops=int(os.getenv("KEY_QUOTA_SKIP_HOPS", "0")),
            ),
        )
        if outcome == "refused":
            raise HTTPException(status_code=429, detail=key_accounts.QUOTA_REFUSED)

        # Step 2: Create session
        session = await create_session(
            address=payload.address,
            session_duration_hours=72,
        )

        # Count the player as online right away, past this instance's throttle.
        await _mark_active_quietly(session.address, force=True)

        # Log the wallet's DOT and WUD holdings, but only after the response
        # is sent - two Subscan round-trips shouldn't slow down the login. A
        # key made in the browser holds nothing yet, so key logins skip it.
        if not payload.keyAccount:
            background_tasks.add_task(log_login_balances, session.address)

        # Step 3: Set secure HTTP cookie
        max_age = int((session.expires_at - datetime.now(timezone.utc)).total_seconds())
        response.set_cookie(
            key="session_token",
            value=session.token,
            max_age=max_age,
            httponly=True,  # Prevent JavaScript access (XSS protection)
            secure=True,  # Only send over HTTPS
            samesite="Lax",  # CSRF protection
            path="/",
        )

        # Step 4: Return response (token not included, it's in the secure cookie)
        return {
            "address": session.address,
            "expiresAt": session.expires_at.isoformat(),
            "sessionDurationHours": session.session_duration_hours,
        }

    except HTTPException:
        # Re-raise HTTP exceptions
        raise
    except AuthenticationError as e:
        raise HTTPException(status_code=401, detail=str(e))
    except Exception as e:
        print(f"Authentication error: {e}")
        raise HTTPException(
            status_code=500,
            detail="Authentication service error. Please try again.",
        )


@router.get("/me", response_model=UserInfoResponse)
async def get_current_user(address: str = Depends(get_current_address)):
    """The logged-in address (from the session cookie) and, for an account started
    with a login key, its key-account state."""
    return UserInfoResponse(address=address, keyAccount=await key_accounts.key_account_info(address))


@router.post("/logout", response_model=LogoutResponse)
async def logout(request: Request, response: Response):
    """
    Clear session and logout user.

    Deletes the secure session cookie.

    Returns:
        LogoutResponse with confirmation message
    """
    try:
        # Get token from cookie
        token = request.cookies.get("session_token")

        if token:
            session = await verify_session_token(token)
            if session:
                await remove_active_player(session.address)
            await clear_session(token)

        # Clear the session cookie
        response.delete_cookie(
            key="session_token",
            path="/",
            httponly=True,
            secure=True,
            samesite="Lax",
        )

        return LogoutResponse(message="Successfully logged out")

    except Exception as e:
        print(f"Logout error: {e}")
        raise HTTPException(status_code=500, detail="Logout failed")


@router.get("/active-players/count", response_model=ActivePlayerCountResponse)
async def get_active_player_count(address: str = Depends(get_current_address)):
    """
    Number of players online: an authenticated request within the last
    15 minutes (backend.active_players.ONLINE_WINDOW). Logged in only - the
    badge asks every few minutes while the tab is visible, and that request
    itself keeps the asking player online.
    """
    return ActivePlayerCountResponse(count=await count_online())


@router.get("/me/roles")
async def get_my_roles(address: str = Depends(get_current_address)):
    """The staff roles of the signed-in wallet, so pages can show reviewer
    tools. Every reviewer route checks the role again itself."""
    granted = await roles.get_roles(address)
    return {
        "reviewer": roles.ROLE_REVIEWER in granted or roles.ROLE_ADMIN in granted,
        "admin": roles.ROLE_ADMIN in granted,
        # The page shows a submission's author their own Delete button.
        "address": address,
    }
