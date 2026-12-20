from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from requests.exceptions import (
    ConnectionError as ConnectionError,  # noqa: A004
)
from requests.exceptions import (
    ConnectTimeout as ConnectTimeout,
)
from requests.exceptions import (
    HTTPError as HTTPError,
)
from requests.exceptions import (
    InvalidSchema as InvalidSchema,
)
from requests.exceptions import (
    InvalidURL as InvalidURL,
)
from requests.exceptions import (
    JSONDecodeError as JSONDecodeError,
)
from requests.exceptions import (
    MissingSchema as MissingSchema,
)
from requests.exceptions import (
    ReadTimeout as ReadTimeout,
)
from requests.exceptions import (
    RequestException as RequestException,
)
from requests.exceptions import (
    SSLError as SSLError,
)
from requests.exceptions import (
    Timeout as Timeout,
)
from requests.exceptions import (
    TooManyRedirects as TooManyRedirects,
)

class CaseInsensitiveDict:
    def __init__(self) -> None: ...
    def __setitem__(self, key: str, value: str) -> None: ...
    def __getitem__(self, key: str) -> str: ...
    def __contains__(self, key: str) -> bool: ...
    def get(self, key: str, default: str | None = None) -> str | None: ...
    def pop(self, key: str, default: str | None = None) -> str | None: ...
    def update(self, other: object) -> None: ...
    def copy(self) -> CaseInsensitiveDict: ...
    def keys(self) -> list[str]: ...
    def items(self) -> list[tuple[str, str]]: ...
    def __len__(self) -> int: ...
    def __iter__(self) -> Iterator[str]: ...


class Response:
    status_code: int
    reason: str
    url: str
    headers: CaseInsensitiveDict
    history: list[Response]
    content: bytes
    encoding: str

    def __init__(
        self,
        status_code: int,
        reason: str,
        url: str,
        headers: CaseInsensitiveDict,
        content: bytes,
    ) -> None: ...
    @property
    def ok(self) -> bool: ...
    @property
    def text(self) -> str: ...
    def json(self) -> Any: ...
    def raise_for_status(self) -> None: ...
    def close(self) -> None: ...
    def __enter__(self) -> Response: ...
    def __exit__(
        self, exc_type: object, exc_value: object, traceback: object
    ) -> bool: ...
    def __repr__(self) -> str: ...


class Session:
    headers: CaseInsensitiveDict

    def __init__(self) -> None: ...
    def request(
        self,
        method: str,
        url: str,
        params: dict[str, Any] | None = None,
        data: object = None,
        headers: dict[str, str] | CaseInsensitiveDict | None = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
        json: object = None,
    ) -> Response: ...
    def get(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | CaseInsensitiveDict | None = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
    ) -> Response: ...
    def post(
        self,
        url: str,
        data: object = None,
        json: object = None,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | CaseInsensitiveDict | None = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
    ) -> Response: ...
    def put(
        self,
        url: str,
        data: object = None,
        json: object = None,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | CaseInsensitiveDict | None = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
    ) -> Response: ...
    def patch(
        self,
        url: str,
        data: object = None,
        json: object = None,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | CaseInsensitiveDict | None = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
    ) -> Response: ...
    def delete(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | CaseInsensitiveDict | None = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
    ) -> Response: ...
    def head(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | CaseInsensitiveDict | None = None,
        timeout: float | None = None,
        allow_redirects: bool = False,
    ) -> Response: ...
    def options(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | CaseInsensitiveDict | None = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
    ) -> Response: ...
    def close(self) -> None: ...
    def __enter__(self) -> Session: ...
    def __exit__(
        self, exc_type: object, exc_value: object, traceback: object
    ) -> bool: ...


def session() -> Session: ...
def request(
    method: str,
    url: str,
    params: dict[str, Any] | None = None,
    data: object = None,
    headers: dict[str, str] | CaseInsensitiveDict | None = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
    json: object = None,
) -> Response: ...
def get(
    url: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | CaseInsensitiveDict | None = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
) -> Response: ...
def post(
    url: str,
    data: object = None,
    json: object = None,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | CaseInsensitiveDict | None = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
) -> Response: ...
def put(
    url: str,
    data: object = None,
    json: object = None,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | CaseInsensitiveDict | None = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
) -> Response: ...
def patch(
    url: str,
    data: object = None,
    json: object = None,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | CaseInsensitiveDict | None = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
) -> Response: ...
def delete(
    url: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | CaseInsensitiveDict | None = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
) -> Response: ...
def head(
    url: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | CaseInsensitiveDict | None = None,
    timeout: float | None = None,
    allow_redirects: bool = False,
) -> Response: ...
def options(
    url: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | CaseInsensitiveDict | None = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
) -> Response: ...
