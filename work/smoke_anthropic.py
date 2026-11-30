"""One small live Anthropic call using a synthetic passage.

Run from paAI:

    .venv/bin/python work/smoke_anthropic.py

This does not read documents from the database.
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django

django.setup()

from knowledge.retrieval.base import Passage
from knowledge.services.ai import summarize_passages


def main() -> int:
    passage = Passage(
        passage_id="p-smoke-0000",
        document_id=0,
        project_id=0,
        filename="smoke.md",
        heading="Sticky notes",
        text=(
            "The workshop used blue sticky notes for parking-lot ideas.\n"
            "No owner, date, or decision was recorded.\n"
        ),
        start_line=1,
        end_line=2,
    )
    try:
        payload = summarize_passages([passage])
    except Exception as exc:
        print("smoke_failed", exc.__class__.__name__)
        return 1
    print(
        "smoke_ok",
        "model=" + str(payload.get("model_name", "")),
        "overview_chars=" + str(len(payload.get("overview", ""))),
        "decisions=" + str(len(payload.get("decisions", []))),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
