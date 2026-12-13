"""Build a retrieval index (chunk + embed every ingested document).

Examples (PowerShell):
    python scripts\\build_index.py --name structure-200 --strategy structure --size 200 --overlap 40 --activate
    python scripts\\build_index.py --name fixed-128 --strategy fixed --size 128 --overlap 32
"""

from __future__ import annotations

import argparse
import json
import sys

from enterprisemind.config import get_settings
from enterprisemind.db.session import make_engine, make_session_factory
from enterprisemind.embeddings.encoder import SentenceTransformerEncoder
from enterprisemind.ingestion.chunker import ChunkingConfig
from enterprisemind.retrieval.indexing import IndexingService


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build a retrieval index")
    ap.add_argument("--name", required=True)
    ap.add_argument("--strategy", choices=["fixed", "recursive", "structure"], default="structure")
    ap.add_argument("--size", type=int, default=200, help="chunk size in model tokens")
    ap.add_argument("--overlap", type=int, default=40)
    ap.add_argument("--no-context", action="store_true", help="do not prepend title/heading path")
    ap.add_argument("--model", default=None, help="override EM_EMBEDDING_MODEL")
    ap.add_argument("--activate", action="store_true")
    args = ap.parse_args(argv)

    settings = get_settings()
    encoder = SentenceTransformerEncoder(
        args.model or settings.embedding_model, device=settings.embedding_device
    )
    service = IndexingService(make_session_factory(make_engine(settings.database_url)), encoder)
    cfg = ChunkingConfig(args.strategy, args.size, args.overlap, not args.no_context)
    if cfg.chunk_size > encoder.max_tokens:
        print(
            f"WARNING: chunk size {cfg.chunk_size} exceeds the model input limit "
            f"({encoder.max_tokens} tokens); the tail of long chunks will be truncated."
        )
    stats = service.build(args.name, cfg, activate=args.activate)
    print(
        json.dumps(
            stats.__dict__
            | {"config": cfg.label, "model": encoder.model_id, "activated": args.activate},
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
