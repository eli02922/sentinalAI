import hmac
from collections.abc import Callable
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


def require_operator_role(role: str) -> Callable[..., str]:
    def authenticate_operator(
        settings: Annotated[Settings, Depends(get_settings)],
        operator_id: Annotated[str | None, Header(alias="X-Operator-Id")] = None,
        api_key: Annotated[str | None, Header(alias="X-Operator-Key")] = None,
    ) -> str:
        if operator_id is None or api_key is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid operator credentials"
            )

        configured_key = settings.operator_api_keys.get(operator_id)
        if configured_key is None or not hmac.compare_digest(
            api_key, configured_key.get_secret_value()
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid operator credentials"
            )
        if role not in settings.operator_roles.get(operator_id, []):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role")
        return operator_id

    return authenticate_operator


def authenticate_operator(
    settings: Annotated[Settings, Depends(get_settings)],
    operator_id: Annotated[str | None, Header(alias="X-Operator-Id")] = None,
    api_key: Annotated[str | None, Header(alias="X-Operator-Key")] = None,
) -> str:
    if operator_id is None or api_key is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid operator credentials")

    configured_key = settings.operator_api_keys.get(operator_id)
    if configured_key is None or not hmac.compare_digest(
        api_key, configured_key.get_secret_value()
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid operator credentials")
    return operator_id
