"""Pure text helpers: frontmatter, stemming, Jaccard, heading slugs, link extraction."""
from __future__ import annotations

import re
from dataclasses import dataclass

NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
_FENCE = re.compile(r"^(```|~~~).*?^\1[ \t]*$", re.M | re.S)
_INLINE_CODE = re.compile(r"`[^`\n]*`")
_INLINE_LINK = re.compile(r"!?\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+[^)]*)?\)")
_REF_LINK = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*<?(\S+?)>?(?:\s|$)", re.M)
_HEADING = re.compile(r"^ {0,3}#{1,6}\s+(.+?)\s*#*\s*$", re.M)


@dataclass(frozen=True)
class Frontmatter:
    fields: dict[str, str]
    body: str


def parse_frontmatter(text: str) -> Frontmatter | None:
    """Return None unless `---` opens at byte zero (no BOM, no leading blank) and a closing `---` exists."""
    m = re.match(r"---[ \t]*\r?\n", text)
    if not m:
        return None
    close = re.search(r"^---[ \t]*\r?$", text[m.end():], re.M)
    if not close:
        return None
    block = text[m.end(): m.end() + close.start()]
    body = text[m.end() + close.end():].lstrip("\r\n")
    out: dict[str, str] = {}
    for line in block.splitlines():
        km = re.match(r"^([A-Za-z_][\w-]*):[ \t]*(.*)$", line)
        if km:
            out[km.group(1)] = km.group(2).strip()
    return Frontmatter(out, body)


def is_quoted(value: str) -> bool:
    return len(value) >= 2 and value[0] in "\"'" and value[-1] == value[0]


def unquote(value: str) -> str:
    return value[1:-1] if is_quoted(value) else value


def stem(word: str) -> str:
    for suf in ("ing", "ed", "es", "s"):
        if word.endswith(suf) and len(word) - len(suf) >= 4 and not word.endswith("ss"):
            return word[: -len(suf)]
    return word


def tokens(text: str, stopwords: frozenset[str]) -> frozenset[str]:
    return frozenset(
        stem(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in stopwords and len(w) > 1
    )


def jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def slugify(heading: str) -> str:
    slug = re.sub(r"[^\w\s-]", "", heading.lower()).strip()
    return re.sub(r"\s", "-", slug)


def strip_code(text: str) -> str:
    return _INLINE_CODE.sub("", _FENCE.sub("", text))


def anchors(text: str) -> set[str]:
    """GitHub-style heading slugs, with -1, -2 suffixes for duplicates."""
    seen: dict[str, int] = {}
    out: set[str] = set()
    for h in _HEADING.findall(_FENCE.sub("", text)):
        base = slugify(h)
        n = seen.get(base, 0)
        out.add(base if n == 0 else f"{base}-{n}")
        seen[base] = n + 1
    return out


def link_targets(text: str) -> list[str]:
    code_free = strip_code(text)
    return _INLINE_LINK.findall(code_free) + _REF_LINK.findall(code_free)
