"""Single-line JSON diagnostics for the local webhook and worker consoles."""

import json
from datetime import UTC, datetime


def emit(event: str, **safe_fields) -> None:
    # Callers supply only generated identifiers, fixed categories and counts.
    record = {"timestamp": datetime.now(UTC).isoformat(), "event": event, **safe_fields}
    try:
        print(json.dumps(record), flush=True)
    except OSError:
        # A closed console must not change a webhook response or a worker transaction.
        pass
