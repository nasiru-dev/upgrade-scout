"""HTTP client with conservative retries for read-only health checks."""
import json

from urllib3 import PoolManager
from urllib3.util.retry import Retry

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def build_retry(total: int = 3) -> Retry:
    # Only retry idempotent verbs; never replay a POST to a service.
    return Retry(
        total=total,
        backoff_factor=0.5,
        status_forcelist=(502, 503, 504),
        method_whitelist=SAFE_METHODS,
    )


def build_pool(total_retries: int = 3) -> PoolManager:
    return PoolManager(retries=build_retry(total_retries), timeout=5.0)


def fetch_version(pool: PoolManager, url: str) -> str:
    resp = pool.request("GET", url)
    if resp.status != 200:
        raise RuntimeError(f"{url} returned HTTP {resp.status}")
    return json.loads(resp.data.decode("utf-8"))["version"]
