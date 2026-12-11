"""HTTP reads of the Orbitly API running in this container."""

import json
import urllib.error
import urllib.request


class ApiError(RuntimeError):
    """Orbitly did not return a usable API response."""


def fetch_json(url: str, timeout: float = 10.0) -> object:
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = getattr(response, "status", 200)
            if status != 200:
                raise ApiError(f"{url} returned HTTP {status}")
            body = response.read()
    except urllib.error.HTTPError as exc:
        raise ApiError(f"{url} returned HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise ApiError(f"{url} failed: {exc.reason}") from exc
    try:
        return json.loads(body.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ApiError(f"{url} returned invalid JSON") from exc
