from __future__ import annotations

import hashlib
from pathlib import Path

try:
    from .parser import Card, extract_blocks, iter_tex_files
except ImportError:  # pragma: no cover - support direct script execution
    from parser import Card, extract_blocks, iter_tex_files


def collect_cards(
    inputs: list[Path],
    recursive: bool = True,
    extensions: tuple[str, ...] = (".tex",),
) -> list[Card]:
    cards: list[Card] = []
    for tex_file in iter_tex_files(inputs, recursive=recursive, extensions=extensions):
        cards.extend(extract_blocks(tex_file.read_text(encoding="utf-8"), str(tex_file)))
    return cards


def _stable_anki_id(seed: str) -> int:
    digest = hashlib.sha1(seed.encode("utf-8")).hexdigest()
    return int(digest[:8], 16)


def build_apkg(deck_name: str, cards: list[Card], output_path: Path) -> None:
    try:
        import genanki
    except ImportError as exc:  # pragma: no cover - runtime dependency guard
        raise SystemExit(
            "genanki is required to build .apkg files. Install dependencies with `pip install -r requirements.txt`."
        ) from exc

    if not cards:
        raise SystemExit("No cards found. Confirm your LaTeX files contain supported environments.")

    model_id = _stable_anki_id(f"model::{deck_name}::latex-notes")
    deck_id = _stable_anki_id(f"deck::{deck_name}")

    model = genanki.Model(
        model_id,
        "LaTeX Notes Model",
        fields=[
            {"name": "Front"},
            {"name": "Back"},
            {"name": "Source"},
        ],
        templates=[
            {
                "name": "Card 1",
                "qfmt": "<div class='front'>{{Front}}</div><div class='meta'>{{Source}}</div>",
                "afmt": "{{FrontSide}}<hr id='answer'><div class='back'>{{Back}}</div>",
            }
        ],
        css="""
            .card { font-family: Georgia, serif; font-size: 20px; color: #222; background: #fffdf7; }
            .front { font-weight: 700; margin-bottom: 0.5rem; }
            .back { line-height: 1.45; }
            .meta { margin-top: 1rem; font-size: 13px; color: #666; }
        """,
    )

    deck = genanki.Deck(deck_id, deck_name)
    for card in cards:
        note = genanki.Note(
            model=model,
            fields=[card.front, card.back, card.source_ref],
            tags=card.tags,
        )
        deck.add_note(note)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    genanki.Package(deck).write_to_file(str(output_path))
