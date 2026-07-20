# LaTeX to Anki Deck

Convert theorem-like LaTeX environments into an Anki `.apkg` deck, based on my personal LaTeX preamble settings.

## Supported Environments

The parser extracts these environments:

- `defn` (Definition)
- `thm` (Theorem)
- `prop` (Proposition)
- `lem` (Lemma)
- `cor` (Corollary)

Example:

```latex
\begin{defn}[Group]
A group is a set $G$ with a binary operation satisfying associativity,
identity, and inverses.
\end{defn}

\begin{thm}[Lagrange]
For a finite group $G$, the order of every subgroup divides $|G|$.
\end{thm}
```

## Install

```bash
pip install -r requirements.txt
```

## Run

```bash
python cli.py notes/ -o output/math.apkg --deck-name "Math Notes"
```

Multiple inputs are supported:

```bash
python cli.py lecture1.tex lecture2.tex notes/ -o output/all.apkg
```

Optional arguments:

- `--no-recursive`: only scan top-level files in provided directories.
- `--extensions .tex,.ltx`: parse additional LaTeX file extensions.

## Output

Each Anki card contains:

- Front: environment label + optional title
- Back: environment body
- Source: file path + line number
