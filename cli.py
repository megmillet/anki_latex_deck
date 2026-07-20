from __future__ import annotations

import argparse
from pathlib import Path

try:
    from .build import build_apkg, collect_cards
except ImportError:  # pragma: no cover - support direct script execution
    from build import build_apkg, collect_cards


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Parse LaTeX theorem-like environments into an Anki deck."
    )
    parser.add_argument(
        "inputs",
        nargs="+",
        help="One or more .tex files or directories to scan.",
    )
    parser.add_argument(
        "-o",
        "--output",
        required=True,
        help="Output .apkg file path.",
    )
    parser.add_argument(
        "--deck-name",
        default="LaTeX Notes",
        help="Anki deck name.",
    )
    parser.add_argument(
        "--no-recursive",
        action="store_true",
        help="Only scan top-level .tex files in directories.",
    )
    parser.add_argument(
        "--extensions",
        default=".tex",
        help="Comma-separated LaTeX extensions to scan, e.g. .tex,.ltx",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    input_paths = [Path(item) for item in args.inputs]
    missing_paths = [path for path in input_paths if not path.exists()]
    if missing_paths:
        missing = ", ".join(str(path) for path in missing_paths)
        raise SystemExit(f"Input path not found: {missing}")

    extensions = tuple(
        ext.strip().lower() if ext.strip().startswith(".") else f".{ext.strip().lower()}"
        for ext in args.extensions.split(",")
        if ext.strip()
    )
    if not extensions:
        raise SystemExit("At least one extension must be provided via --extensions.")

    cards = collect_cards(
        input_paths,
        recursive=not args.no_recursive,
        extensions=extensions,
    )
    build_apkg(args.deck_name, cards, Path(args.output))
    print(f"Wrote {len(cards)} cards to {args.output}")


if __name__ == "__main__":
    main()
