"""Minimal read-only parser for Valve's KeyValues text format (libraryfolders.vdf, appmanifest_*.acf)."""
from __future__ import annotations

_ESCAPES = {"n": "\n", "t": "\t", "\\": "\\", '"': '"'}


def _tokenize(text: str) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch.isspace():
            i += 1
        elif text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j == -1 else j + 1
        elif ch in "{}":
            tokens.append((ch, ch))
            i += 1
        elif ch == '"':
            j = i + 1
            buf: list[str] = []
            while j < n and text[j] != '"':
                if text[j] == "\\" and j + 1 < n:
                    buf.append(_ESCAPES.get(text[j + 1], text[j + 1]))
                    j += 2
                else:
                    buf.append(text[j])
                    j += 1
            if j >= n:
                raise ValueError("unterminated string")
            tokens.append(("s", "".join(buf)))
            i = j + 1
        else:
            raise ValueError(f"unexpected character {ch!r}")
    return tokens


def _block(tokens: list[tuple[str, str]], pos: int, nested: bool = False) -> tuple[dict, int]:
    out: dict = {}
    while pos < len(tokens):
        kind, value = tokens[pos]
        if kind == "}":
            if not nested:
                raise ValueError("unexpected closing brace")
            return out, pos + 1
        if kind != "s":
            raise ValueError("expected a key")
        pos += 1
        if pos >= len(tokens):
            raise ValueError("key without value")
        kind2, value2 = tokens[pos]
        if kind2 == "{":
            child, pos = _block(tokens, pos + 1, nested=True)
            out[value] = child
        elif kind2 == "s":
            out[value] = value2
            pos += 1
        else:
            raise ValueError("unexpected brace")
    if nested:
        raise ValueError("missing closing brace")
    return out, pos


def parse(text: str) -> dict:
    tokens = _tokenize(text)
    obj, pos = _block(tokens, 0)
    if pos != len(tokens):
        raise ValueError("unbalanced braces")
    return obj
