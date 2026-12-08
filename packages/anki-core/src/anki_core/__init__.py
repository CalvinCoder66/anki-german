from __future__ import annotations

import truststore

# Python's own certificate list rejects some sites Windows trusts (kaikki.org, dwds.de).
truststore.inject_into_ssl()

__all__: list[str] = []
