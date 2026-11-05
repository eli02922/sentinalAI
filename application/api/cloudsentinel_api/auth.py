import hmac
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status

from cloudsentinel_api.config import Settings, get_settings


def authenticate_source(
    settings: Annotated[Settings, Depends(get_settings)],
    source_id: Annotated[str | None, Header(alias="X-Source-Id")] = None,
    api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
) -> str:
    if source_id is None or api_key is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid source credentials"
        )

    configured_key = settings.source_api_keys.get(source_id)
    if configured_key is None or not hmac.compare_digest(
        api_key, configured_key.get_secret_value()
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid source credentials"
        )

    return source_id
