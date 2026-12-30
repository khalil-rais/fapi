import secrets
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import APIKeyHeader

api_key_header = APIKeyHeader(
    name="X-API-Key",
    auto_error=False,
    description="API-Key für geschützte `/api/v1`-Endpunkte",
)


async def require_api_key(
    request: Request,
    provided_key: Annotated[str | None, Depends(api_key_header)],
) -> str:
    expected_key: str = request.app.state.settings.api_key.get_secret_value()
    # Als Bytes vergleichen: compare_digest akzeptiert bei Strings nur ASCII.
    if provided_key is None or not secrets.compare_digest(
        provided_key.encode(), expected_key.encode()
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Ungültiger oder fehlender API-Key.",
        )
    return provided_key
