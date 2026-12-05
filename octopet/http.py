"""HTTPS transport for GitHub requests."""
from __future__ import annotations

import ssl
import sys
import urllib.request
from functools import lru_cache


@lru_cache(maxsize=1)
def _tls_context() -> ssl.SSLContext:
    if sys.platform == "win32" and sys.version_info >= (3, 10):
        from truststore import SSLContext

        # Windows can build the certificate chain using its native trust policy.
        return SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    return ssl.create_default_context()


def open_url(request: urllib.request.Request, *, timeout: int):
    return urllib.request.urlopen(request, timeout=timeout, context=_tls_context())
