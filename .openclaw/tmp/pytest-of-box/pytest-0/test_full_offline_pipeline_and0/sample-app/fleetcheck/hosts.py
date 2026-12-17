"""Normalise internationalised service hostnames for logs and TLS checks."""
from urllib.parse import urlsplit

import idna


def ascii_host(url: str) -> str:
    host = urlsplit(url).hostname or ""
    return idna.encode(host, uts46=True).decode("ascii")
