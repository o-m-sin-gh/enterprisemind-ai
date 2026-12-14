"""Delete request traces older than EM_TRACE_RETENTION_DAYS (default 14).

    python scripts\\prune_traces.py            # uses the configured retention
    python scripts\\prune_traces.py --days 3

Traces hold timings, token counts and ids only, but they still say who used the system when,
so they are kept for a limited time. Run it from a scheduler (cron, Task Scheduler).
"""

from __future__ import annotations

import argparse

from enterprisemind.config import get_settings
from enterprisemind.db.session import make_engine, make_session_factory
from enterprisemind.observability.store import TraceStore


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--days", type=int, default=settings.trace_retention_days)
    args = ap.parse_args(argv)
    store = TraceStore(make_session_factory(make_engine(settings.database_url)))
    print(f"deleted {store.prune(args.days)} trace(s) older than {args.days} day(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
