"""Import shim for the sibling ``utils`` package.

``service_gateway`` is consumed two ways:

* inside a project tree as ``src.service_gateway`` next to ``src.utils``
  (relative import), and
* as an installed distribution, where ``service_gateway`` and ``utils`` are
  both top-level packages (absolute import).

Every module in this package imports the HTTP primitives from here so the
lookup lives in one place and both layouts resolve the *same* module objects.
"""

from __future__ import annotations

try:  # project layout: src/service_gateway + src/utils
    from ..utils.http_client import ClientRequest, ClientResponse
except ImportError:  # installed layout: top-level service_gateway + utils
    from utils.http_client import ClientRequest, ClientResponse  # type: ignore[no-redef]

__all__ = ["ClientRequest", "ClientResponse"]
