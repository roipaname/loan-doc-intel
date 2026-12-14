"""Upload each PDF once with the Files API, then reference it by file_id.

Why: extraction and citation-verification both read the same PDF. Uploading once
means we don't send the base64 bytes with every request. Upload/list/delete are free;
you only pay for the tokens when a file is used in a message.

Security: uploaded files are visible to every API key in the workspace. File ids are
kept in a LOCAL map and never accepted from users, or one user could read another's file.

    uv run python -m src.files_api --upload      # upload every PDF in data/documents
    uv run python -m src.files_api --list
    uv run python -m src.files_api --cleanup     # delete everything we uploaded
"""

import argparse
import hashlib
import json
from functools import lru_cache
from pathlib import Path

import anthropic
from loguru import logger

from src.config import DOCS_DIR, FILE_IDS, USE_FILES_API

UPLOAD_TTL_SECONDS = 7 * 24 * 3600  # files expire on their own after a week


@lru_cache
def get_client() -> anthropic.Anthropic:
    return anthropic.Anthropic()


def _load_map() -> dict:
    return json.loads(FILE_IDS.read_text()) if FILE_IDS.exists() else {}


def _save_map(m: dict) -> None:
    FILE_IDS.write_text(json.dumps(m, indent=2))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def upload(path: Path) -> str:
    """Return a file_id for this PDF, uploading only if it's new or has changed."""
    m = _load_map()
    digest = _sha256(path)
    cached = m.get(path.name)
    if cached and cached["sha256"] == digest:
        return cached["file_id"]

    with path.open("rb") as f:
        uploaded = get_client().files.upload(
            file=(path.name, f, "application/pdf"),
            expires_in_seconds=UPLOAD_TTL_SECONDS,
        )
    m[path.name] = {"file_id": uploaded.id, "sha256": digest}
    _save_map(m)
    logger.info(f"Uploaded {path.name} → {uploaded.id}")
    return uploaded.id


def document_block(path: Path, citations: bool = False) -> dict:
    """A PDF content block: by file_id if the Files API is on, otherwise inline base64."""
    if USE_FILES_API:
        source = {"type": "file", "file_id": upload(path)}
    else:
        import base64

        source = {
            "type": "base64",
            "media_type": "application/pdf",
            "data": base64.standard_b64encode(path.read_bytes()).decode("utf-8"),
        }
    block = {"type": "document", "source": source, "title": path.name}
    if citations:
        block["citations"] = {"enabled": True}
    return block


def cleanup() -> None:
    m = _load_map()
    for name, entry in m.items():
        try:
            get_client().files.delete(entry["file_id"])
            logger.info(f"Deleted {name} ({entry['file_id']})")
        except anthropic.NotFoundError:
            logger.debug(f"{name} already gone")
    _save_map({})


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage uploaded PDFs")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--upload", action="store_true")
    group.add_argument("--list", action="store_true")
    group.add_argument("--cleanup", action="store_true")
    args = parser.parse_args()

    if args.upload:
        for path in sorted(DOCS_DIR.glob("*.pdf")):
            upload(path)
        logger.success(f"{len(_load_map())} files available by file_id")
    elif args.list:
        for name, entry in _load_map().items():
            print(f"{entry['file_id']}  {name}")
    else:
        cleanup()


if __name__ == "__main__":
    main()
