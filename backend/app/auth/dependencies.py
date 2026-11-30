from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from supabase import AsyncClient, AuthApiError, AuthRetryableError

from app.database.session import DbSession
from app.database.supabase import get_supabase
from app.database.user_profiles import ensure_user_profile

# Reads the "Authorization: Bearer <token>" header. If it's missing or malformed,
# FastAPI answers 401 itself and get_current_user never runs.
# It also adds the "Authorize" button to /docs.
bearer_scheme = HTTPBearer()


class CurrentUser(BaseModel):
    id: UUID
    email: str


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer_scheme)],
    supabase: Annotated[AsyncClient, Depends(get_supabase)],
    session: DbSession,
) -> CurrentUser:
    """Verify the request's Supabase access token and return who it belongs to.

    Also makes sure the user has a user_profiles row, so every protected route can rely on it.
    """
    try:
        # Sends GET <SUPABASE_URL>/auth/v1/user with the token. Supabase checks it.
        response = await supabase.auth.get_user(credentials.credentials)
    except AuthApiError as error:
        if error.status < 500:
            # 4xx from Supabase: the token is fake, expired or signed out.
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED,
                "Invalid or expired token",
                headers={"WWW-Authenticate": "Bearer"},
            ) from error
        raise _auth_unavailable() from error
    except AuthRetryableError as error:
        # Supabase couldn't be reached. Not the user's fault, so not a 401.
        raise _auth_unavailable() from error

    # get_user only returns None when called without a token, which we never do.
    assert response is not None
    user = CurrentUser(id=response.user.id, email=response.user.email)

    await ensure_user_profile(session, user.id, user.email)
    await session.commit()
    return user


# Shorthand for route parameters: `user: CurrentUserDep`.
CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]


def _auth_unavailable() -> HTTPException:
    return HTTPException(
        status.HTTP_503_SERVICE_UNAVAILABLE, "Supabase Auth is unavailable"
    )
