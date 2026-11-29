"""HTTP-клиент с дисковым кэшем и фиксацией времени загрузки.

Кэш нужен не для скорости, а для воспроизводимости: повторный запуск на том же
срезе не должен молча подменять данные новыми.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from typing import Any, Optional

import requests

from .config import CACHE
from .models import utc_now

USER_AGENT = "IzvarinoRadar/0.1 (research prototype; contact: case-team)"


@dataclass
class CachedResponse:
    payload: Any
    fetched_at: str
    from_cache: bool
    url: str


def _key(url: str, params: dict[str, Any] | None) -> str:
    raw = url + "|" + json.dumps(params or {}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def get_json(
    url: str,
    params: dict[str, Any] | None = None,
    *,
    timeout: int = 60,
    retries: int = 3,
    use_cache: bool = True,
) -> CachedResponse:
    CACHE.mkdir(parents=True, exist_ok=True)
    key = _key(url, params)
    path = CACHE / f"{key}.json"

    if use_cache and path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        return CachedResponse(data["payload"], data["fetched_at"], True, data["url"])

    last_error: Optional[Exception] = None
    for attempt in range(retries):
        try:
            resp = requests.get(
                url,
                params=params,
                timeout=timeout,
                headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            )
            if resp.status_code >= 500:
                raise requests.HTTPError(f"HTTP {resp.status_code}")
            resp.raise_for_status()
            payload = resp.json()
            fetched_at = utc_now()
            path.write_text(
                json.dumps(
                    {"url": resp.url, "fetched_at": fetched_at, "payload": payload},
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            return CachedResponse(payload, fetched_at, False, resp.url)
        except Exception as exc:  # noqa: BLE001 - нужен статус источника, а не падение
            last_error = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Не удалось получить {url}: {last_error}")
