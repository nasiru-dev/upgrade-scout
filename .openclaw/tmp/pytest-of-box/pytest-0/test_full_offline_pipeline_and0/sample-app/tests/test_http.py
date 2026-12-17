import json

from urllib3 import HTTPResponse

from fleetcheck.http import SAFE_METHODS, build_pool, build_retry, fetch_version


def test_retry_only_idempotent_methods():
    r = build_retry(4)
    assert r.total == 4
    assert r.is_retry("GET", 503)
    assert not r.is_retry("POST", 503)


def test_pool_carries_retry_policy():
    pool = build_pool(2)
    assert pool.connection_pool_kw["retries"].total == 2


class _FakePool:
    def request(self, method, url):
        return HTTPResponse(body=json.dumps({"version": "2.5.1"}).encode(), status=200, preload_content=True)


def test_fetch_version_parses_json():
    assert fetch_version(_FakePool(), "https://x/version") == "2.5.1"
