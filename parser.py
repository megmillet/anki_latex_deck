from __future__ import annotations

from dataclasses import dataclass
import re
from pathlib import Path
from typing import Iterable


SUPPORTED_ENVIRONMENTS = {
    "defn": "Definition",
    "thm": "Theorem",
    "prop": "Proposition",
    "lem": "Lemma",
    "cor": "Corollary",
}


@dataclass(frozen=True)
class Card:
    kind: str
    title: str
    body: str
    source_file: str
    line_number: int

    @property
    def tags(self) -> list[str]:
        return [self.kind]

    @property
    def source_ref(self) -> str:
        return f"{self.source_file}:{self.line_number}"

    @property
    def front(self) -> str:
        label = SUPPORTED_ENVIRONMENTS.get(self.kind, self.kind.title())
        if self.title:
            return f"{label}: {self.title}"
        return label

    @property
    def back(self) -> str:
        return self.body.strip()


def strip_comments(text: str) -> str:
    lines: list[str] = []
    for raw_line in text.splitlines():
        line: list[str] = []
        escaped = False
        for character in raw_line:
            if character == "%" and not escaped:
                break
            escaped = character == "\\" and not escaped
            if character != "%":
                line.append(character)
        lines.append("".join(line))
    return "\n".join(lines)


def extract_blocks(text: str, source_file: str) -> list[Card]:
    cleaned = strip_comments(text)
    pattern = re.compile(
        r"\\begin\{(?P<kind>defn|thm|prop|lem|cor)\}(?:\[(?P<title>.*?)\])?"
        r"(?P<body>.*?)\\end\{(?P=kind)\}",
        re.DOTALL,
    )

    cards: list[Card] = []
    for match in pattern.finditer(cleaned):
        kind = match.group("kind")
        title = (match.group("title") or "").strip()
        body = match.group("body").strip()
        line_number = cleaned.count("\n", 0, match.start()) + 1
        cards.append(
            Card(
                kind=kind,
                title=title,
                body=body,
                source_file=source_file,
                line_number=line_number,
            )
        )
    return cards


def iter_tex_files(
    paths: Iterable[Path],
    recursive: bool = True,
    extensions: tuple[str, ...] = (".tex",),
) -> list[Path]:
    normalized_extensions = {ext.lower() for ext in extensions}
    tex_files: list[Path] = []
    for path in paths:
        if path.is_file() and path.suffix.lower() in normalized_extensions:
            tex_files.append(path)
        elif path.is_dir():
            if recursive:
                for extension in normalized_extensions:
                    tex_files.extend(sorted(path.rglob(f"*{extension}")))
            else:
                for extension in normalized_extensions:
                    tex_files.extend(sorted(path.glob(f"*{extension}")))
    return sorted({file_path.resolve() for file_path in tex_files})
