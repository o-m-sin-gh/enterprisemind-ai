"""One-command demo setup. Safe to run again: every step skips work that is already done.

    # Docker (after `docker compose up -d --build`):
    docker compose exec api python scripts/setup_demo.py
    # Host (venv active, database up):
    python scripts\\setup_demo.py

Steps: database migrations -> render the PDF documents -> ingest the 24 synthetic documents
-> build and activate the semantic index -> seed employees, leave, tickets and login accounts
(EM_DEMO_PASSWORD sets their password) -> train the MiniLM intent classifier if missing.
Downloads the MiniLM embedding model on first use unless the image already contains it.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import time

from sqlalchemy import select

from enterprisemind.config import PROJECT_ROOT, get_settings
from enterprisemind.db.models import RetrievalIndex
from enterprisemind.db.session import make_engine, make_session_factory

INDEX = ["--name", "structure-200-40", "--strategy", "structure", "--size", "200",
         "--overlap", "40", "--activate"]  # fmt: skip


def run(title: str, *args: str) -> None:
    print(f"\n== {title}", flush=True)
    t0 = time.perf_counter()
    subprocess.run([sys.executable, *args], cwd=PROJECT_ROOT, check=True)
    print(f"   done in {time.perf_counter() - t0:.1f} s", flush=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--skip-intent", action="store_true", help="do not train the intent model")
    args = ap.parse_args(argv)
    settings = get_settings()
    if not os.environ.get("EM_DEMO_PASSWORD"):
        print("note: EM_DEMO_PASSWORD is not set, so the demo accounts get no password and "
              "nobody can log in. Set it in .env and run this script again.")  # fmt: skip

    run("database migrations", "-m", "alembic", "upgrade", "head")
    run("render PDF documents", "scripts/build_corpus.py")
    run("ingest documents (duplicates are skipped)", "scripts/ingest_corpus.py")

    sf = make_session_factory(make_engine(settings.database_url))
    with sf() as s:
        active = s.scalar(select(RetrievalIndex).where(RetrievalIndex.is_active.is_(True)))
    if active is None:
        run("build the semantic index (downloads MiniLM on first use)", "scripts/build_index.py",
            *INDEX)  # fmt: skip
    else:
        print(f"\n== semantic index: '{active.name}' is already active, skipped")

    run("seed synthetic HR/IT records and accounts", "scripts/seed_synthetic.py")

    if args.skip_intent or (settings.intent_model_dir / "meta.json").exists():
        print("\n== intent model: present or skipped")
    else:
        with tempfile.TemporaryDirectory() as tmp:  # keep the committed dev report untouched
            run("train the intent classifier (MiniLM + logistic regression)",
                "scripts/train_intent.py", "--models", "minilm_lr", "--out", tmp,
                "--artifacts", str(settings.intent_model_dir.parent))  # fmt: skip

    print("\nSetup complete. Open the app (Docker: http://127.0.0.1:8080, dev server: "
          "http://127.0.0.1:5173) and sign in as EMP-010 with your EM_DEMO_PASSWORD.")  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
