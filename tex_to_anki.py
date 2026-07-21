#!/usr/bin/env python3
"""
tex_to_anki.py

Parse a LaTeX file (using amsthm-style theorem environments) and build an
Anki flashcard deck (.apkg) with one card per definition / theorem /
proposition / lemma / corollary. Each card is tagged by its environment
type (and, optionally, by the subsection it appears under) so you can
filter/study by category in Anki.

Usage:
    python3 tex_to_anki.py INPUT.tex -o OUTPUT.apkg --deck "My Deck Name"

Requires:
    pip install genanki --break-system-packages
"""

import argparse
import hashlib
import re
import sys

import genanki

# ----------------------------------------------------------------------
# Configuration: map LaTeX environment name -> (human label, Anki tag)
# ----------------------------------------------------------------------
ENV_CONFIG = {
    "defn":  {"label": "Definition",  "tag": "definition"},
    "thm":   {"label": "Theorem",     "tag": "theorem"},
    "prop":  {"label": "Proposition", "tag": "proposition"},
    "lem":   {"label": "Lemma",       "tag": "lemma"},
    "cor":   {"label": "Corollary",   "tag": "corollary"},
}

# ----------------------------------------------------------------------
# Small helpers for balanced-brace parsing (regex alone can't handle
# arbitrarily nested {{ }} groups, which LaTeX macros use constantly).
# ----------------------------------------------------------------------

def find_matching_brace(s, open_idx):
    """Given s[open_idx] == '{', return index of the matching '}'."""
    depth = 0
    for i in range(open_idx, len(s)):
        if s[i] == '{':
            depth += 1
        elif s[i] == '}':
            depth -= 1
            if depth == 0:
                return i
    return -1


def parse_newcommands(text):
    """Scan the preamble for \\newcommand / \\renewcommand definitions.

    Returns a dict: name -> (nargs, body_template) where body_template
    still contains #1, #2, ... placeholders.
    Optional-argument macros (\\newcommand\\foo[1][default]{...}) are
    skipped since they aren't used in this document's environments.
    """
    macros = {}
    pattern = re.compile(r'\\(?:re)?newcommand\*?')
    for m in pattern.finditer(text):
        pos = m.end()

        # command name: either \name or {\name}
        while pos < len(text) and text[pos] in ' \t':
            pos += 1
        if pos >= len(text):
            continue
        if text[pos] == '{':
            end = find_matching_brace(text, pos)
            if end == -1:
                continue
            name_token = text[pos + 1:end].strip()
            pos = end + 1
        else:
            nm = re.match(r'\\([a-zA-Z]+)', text[pos:])
            if not nm:
                continue
            name_token = nm.group(0)
            pos += nm.end()
        if not name_token.startswith('\\'):
            continue
        name = name_token[1:]

        # optional [nargs]
        nargs = 0
        mm = re.match(r'\s*\[(\d+)\]', text[pos:])
        has_optional_default = False
        if mm:
            nargs = int(mm.group(1))
            pos += mm.end()
            # optional default value for an optional first argument
            mm2 = re.match(r'\s*\[', text[pos:])
            if mm2:
                close = text.find(']', pos)
                if close != -1:
                    pos = close + 1
                    has_optional_default = True

        # body
        while pos < len(text) and text[pos] in ' \t\n':
            pos += 1
        if pos >= len(text) or text[pos] != '{':
            continue
        end = find_matching_brace(text, pos)
        if end == -1:
            continue
        body = text[pos + 1:end]

        if has_optional_default:
            # Not needed for this document; skip to be safe.
            continue

        macros[name] = (nargs, body)
    return macros


def expand_macros(text, macros, max_passes=15):
    """Repeatedly expand custom \\newcommand macros in `text`."""
    name_re = re.compile(r'\\([a-zA-Z]+)')
    for _ in range(max_passes):
        out = []
        i = 0
        changed = False
        n = len(text)
        while i < n:
            if text[i] == '\\':
                m = name_re.match(text, i)
                if m and m.group(1) in macros:
                    name = m.group(1)
                    nargs, body = macros[name]
                    k = m.end()
                    args = []
                    ok = True
                    for _a in range(nargs):
                        while k < n and text[k] in ' \t\n':
                            k += 1
                        if k < n and text[k] == '{':
                            close = find_matching_brace(text, k)
                            if close == -1:
                                ok = False
                                break
                            args.append(text[k + 1:close])
                            k = close + 1
                        elif k < n:
                            args.append(text[k])
                            k += 1
                        else:
                            ok = False
                            break
                    if ok:
                        expanded = body
                        for idx, a in enumerate(args, start=1):
                            expanded = expanded.replace('#%d' % idx, a)
                        out.append(expanded)
                        i = k
                        changed = True
                        continue
                out.append(text[i])
                i += 1
            else:
                out.append(text[i])
                i += 1
        text = ''.join(out)
        if not changed:
            break
    return text


# ----------------------------------------------------------------------
# LaTeX environment body -> Anki-friendly HTML
# ----------------------------------------------------------------------

def latex_body_to_html(body, macros):
    text = expand_macros(body, macros)

    # Display math: $$ ... $$  ->  \[ ... \]
    text = re.sub(r'\$\$(.+?)\$\$', lambda m: r'\[' + m.group(1) + r'\]',
                   text, flags=re.DOTALL)
    # Inline math: $ ... $  ->  \( ... \)
    text = re.sub(r'\$(.+?)\$', lambda m: r'\(' + m.group(1) + r'\)',
                   text, flags=re.DOTALL)

    # HTML-escape everything that's left (plain text + math source).
    # MathJax reads the *decoded* text content, so escaping &, <, >
    # here is safe and necessary for valid HTML.
    text = (text.replace('&', '&amp;')
                .replace('<', '&lt;')
                .replace('>', '&gt;'))

    # Simple inline formatting
    text = re.sub(r'\\textit\{(.*?)\}', r'<i>\1</i>', text, flags=re.DOTALL)
    text = re.sub(r'\\textbf\{(.*?)\}', r'<b>\1</b>', text, flags=re.DOTALL)
    text = re.sub(r'\\emph\{(.*?)\}', r'<i>\1</i>', text, flags=re.DOTALL)

    # itemize / enumerate -> <ul>/<ol>, \item -> <li>
    text = re.sub(r'\\begin\{itemize\}(\[[^\]]*\])?', '<ul>', text)
    text = re.sub(r'\\end\{itemize\}', '</ul>', text)
    text = re.sub(r'\\begin\{enumerate\}(\[[^\]]*\])?', '<ol>', text)
    text = re.sub(r'\\end\{enumerate\}', '</ol>', text)

    def convert_list_items(match):
        tag = match.group(1)          # 'ul' or 'ol'
        inner = match.group(2)
        if r'\item' not in inner:
            return match.group(0)
        pieces = re.split(r'\\item\b', inner)
        items = [p.strip() for p in pieces if p.strip()]
        lis = ''.join(f'<li>{p}</li>' for p in items)
        return f'<{tag}>{lis}</{tag}>'

    prev = None
    while prev != text:
        prev = text
        text = re.sub(r'<(ul|ol)>(.*?)</\1>', convert_list_items, text,
                       flags=re.DOTALL)

    # LaTeX line breaks -> <br>
    text = text.replace('\\\\', '<br>')

    # Collapse whitespace / blank lines into paragraph breaks
    text = re.sub(r'\n\s*\n+', '<br><br>', text)
    text = re.sub(r'[ \t]+', ' ', text)
    text = text.strip()

    return text


# ----------------------------------------------------------------------
# Extract theorem-like environments from the whole document
# ----------------------------------------------------------------------

def extract_environments(text):
    """Return a list of dicts: {env, title, body, section, subsection}."""
    envs = list(ENV_CONFIG.keys())
    begin_pattern = re.compile(
        r'\\begin\{(' + '|'.join(envs) + r')\}(?:\[(.*?)\])?',
        re.DOTALL,
    )
    section_pattern = re.compile(
        r'\\(section|subsection)\*?\{((?:[^{}]|\{[^{}]*\})*)\}'
    )

    markers = [(m.start(), m.group(1), m.group(2)) for m in section_pattern.finditer(text)]

    def context_at(pos):
        section = subsection = None
        for mpos, kind, title in markers:
            if mpos > pos:
                break
            if kind == 'section':
                section, subsection = title, None
            else:
                subsection = title
        return section, subsection

    results = []
    pos = 0
    while True:
        m = begin_pattern.search(text, pos)
        if not m:
            break
        env = m.group(1)
        title = (m.group(2) or '').strip()
        end_token = r'\\end\{' + env + r'\}'
        end_match = re.search(end_token, text[m.end():], re.DOTALL)
        if not end_match:
            pos = m.end()
            continue
        body = text[m.end():m.end() + end_match.start()]
        section, subsection = context_at(m.start())
        results.append({
            'env': env,
            'title': title,
            'body': body,
            'section': section,
            'subsection': subsection,
        })
        pos = m.end() + end_match.end()
    return results


# ----------------------------------------------------------------------
# Tag sanitizing (Anki tags can't contain spaces)
# ----------------------------------------------------------------------

def sanitize_tag(s):
    s = s.strip()
    s = re.sub(r'\\[a-zA-Z]+\{([^{}]*)\}', r'\1', s)  # strip stray \cmd{...}
    s = re.sub(r'[^A-Za-z0-9]+', '_', s)
    s = re.sub(r'_+', '_', s).strip('_')
    return s.lower()


# ----------------------------------------------------------------------
# genanki model / deck construction
# ----------------------------------------------------------------------

def stable_id(seed_str):
    """Deterministic id derived from a string, so re-running the script on
    the same source produces the same note/model/deck ids (safe updates)."""
    h = hashlib.sha256(seed_str.encode('utf-8')).hexdigest()
    return int(h[:12], 16) % (1 << 31)


def build_model():
    return genanki.Model(
        stable_id('math500-theorem-model-v1'),
        'Math Definitions/Theorems',
        fields=[
            {'name': 'Front'},
            {'name': 'Back'},
        ],
        templates=[
            {
                'name': 'Card 1',
                'qfmt': '{{Front}}',
                'afmt': '{{FrontSide}}<hr id="answer">{{Back}}',
            },
        ],
        css="""
            .card {
                font-family: Georgia, "Times New Roman", serif;
                font-size: 20px;
                text-align: left;
                color: #1a1a1a;
                background-color: #fafafa;
                padding: 20px;
                line-height: 1.5;
            }
            hr#answer { margin: 16px 0; border: none; border-top: 1px solid #ccc; }
            ul, ol { margin: 8px 0; padding-left: 28px; }
            .kicker { font-size: 14px; text-transform: uppercase; letter-spacing: 0.05em;
                      color: #888; margin-bottom: 4px; }
            .title { font-weight: bold; }
        """,
    )


def build_deck(envs_data, deck_name, macros):
    model = build_model()
    deck = genanki.Deck(stable_id('math500::' + deck_name), deck_name)

    counts = {}
    for i, item in enumerate(envs_data):
        env = item['env']
        cfg = ENV_CONFIG[env]
        counts[env] = counts.get(env, 0) + 1

        title = item['title'] or f"{cfg['label']} {counts[env]}"
        html_body = latex_body_to_html(item['body'], macros)

        front = f'<div class="kicker">{cfg["label"]}</div><div class="title">{title}</div>'
        back = html_body

        tags = [cfg['tag']]
        if item['subsection']:
            tags.append('topic::' + sanitize_tag(item['subsection']))
        elif item['section']:
            tags.append('topic::' + sanitize_tag(item['section']))

        note_key = f"{env}|{title}|{i}"
        note = genanki.Note(
            model=model,
            fields=[front, back],
            tags=tags,
            guid=genanki.guid_for(note_key),
        )
        deck.add_note(note)

    return deck


# ----------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', help='Path to the .tex source file')
    parser.add_argument('-o', '--output', default='deck.apkg',
                         help='Output .apkg path (default: deck.apkg)')
    parser.add_argument('--deck', default='Math Definitions & Theorems',
                         help='Anki deck name')
    args = parser.parse_args()

    with open(args.input, 'r', encoding='utf-8') as f:
        text = f.read()

    macros = parse_newcommands(text)
    envs_data = extract_environments(text)
    if not envs_data:
        print('No definition/theorem/proposition/lemma/corollary '
              'environments found.', file=sys.stderr)
        sys.exit(1)

    deck = build_deck(envs_data, args.deck, macros)
    genanki.Package(deck).write_to_file(args.output)

    by_type = {}
    for item in envs_data:
        by_type[item['env']] = by_type.get(item['env'], 0) + 1
    print(f"Wrote {len(envs_data)} cards to {args.output}")
    for env, cfg in ENV_CONFIG.items():
        print(f"  {cfg['label']}: {by_type.get(env, 0)}")


if __name__ == '__main__':
    main()