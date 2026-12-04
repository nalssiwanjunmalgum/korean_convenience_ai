"""API 키 인증 (D1, 2026-12-02 확정).

- 전달: 요청 헤더 `Authorization: Bearer <키>`. scheme 은 대소문자 구분 없이 Bearer 만 허용.
- 키 목록: 설정 API_KEYS ("키" 또는 "키:scope1|scope2", 쉼표 구분). 코드·저장소에 두지 않는다.
- 권한: scope 가 지정된 키는 그 API 만 허용(아니면 403). scope 없는 키는 전체 허용. 용이성 API scope 는 "ease".
- 만료: 운영자가 설정에서 키를 빼면 이후 요청은 401. 만료일·자동 회전은 범위 밖.
"""

from __future__ import annotations

import hmac
from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import Depends, Header

from app.config import Settings, get_settings
from app.errors import ApiError, ErrorCode

AUTH_HEADER = "Authorization"
BEARER = "bearer"


def _match_key(presented: str, keys: dict[str, frozenset[str] | None]) -> tuple[bool, frozenset[str] | None]:
    """(일치 여부, 허용 scope 집합). scope 집합이 None 이면 모든 API 허용."""
    for key, scopes in keys.items():
        if hmac.compare_digest(presented.encode(), key.encode()):
            return True, scopes
    return False, None


def _bearer_token(header_value: str | None) -> str | None:
    """'Bearer <token>' 에서 token 을 꺼낸다. 형식이 다르면 None."""
    if not header_value:
        return None
    scheme, _, token = header_value.strip().partition(" ")
    token = token.strip()
    if scheme.lower() != BEARER or not token:
        return None
    return token


def require_scope(scope: str) -> Callable[..., Coroutine[Any, Any, None]]:
    async def _dependency(
        authorization: str | None = Header(default=None, alias=AUTH_HEADER),
        settings: Settings = Depends(get_settings),
    ) -> None:
        keys = settings.parsed_api_keys()
        token = _bearer_token(authorization)
        if token is None or not keys:
            raise ApiError(ErrorCode.UNAUTHORIZED, detail="missing/invalid Authorization header or no keys configured")
        matched, scopes = _match_key(token, keys)
        if not matched:
            raise ApiError(ErrorCode.UNAUTHORIZED, detail="key mismatch")
        if scopes is not None and scope not in scopes:
            raise ApiError(ErrorCode.FORBIDDEN, detail=f"scope {scope} not allowed")

    return _dependency
