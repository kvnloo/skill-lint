import pytest

from helpers import J  # noqa: F401  (also puts src/ on sys.path)
from skill_lint.config import DEFAULT_STOPWORDS
from skill_lint.text import anchors, jaccard, link_targets, parse_frontmatter, slugify, stem, tokens


@pytest.mark.parametrize("text", [
    "\ufeff---\nname: a\n---\nbody",   # BOM
    "\n---\nname: a\n---\nbody",       # leading blank line
    " ---\nname: a\n---\nbody",        # leading space
    "---\nname: a\nbody",              # never closed
    "no frontmatter",
])
def test_frontmatter_must_start_at_byte_zero_and_close(text):
    assert parse_frontmatter(text) is None


def test_frontmatter_parses_fields_and_body():
    fm = parse_frontmatter("---\nname: a\ndescription: \"x: y\"\n---\n\nhello\n")
    assert fm.fields == {"name": "a", "description": '"x: y"'}
    assert fm.body == "hello\n"


def test_frontmatter_accepts_crlf():
    assert parse_frontmatter("---\r\nname: a\r\n---\r\nbody").fields["name"] == "a"


@pytest.mark.parametrize("word,expected", [
    ("testing", "test"), ("tested", "test"), ("tests", "test"), ("class", "class"), ("is", "is"), ("sing", "sing"),
])
def test_stem(word, expected):
    assert stem(word) == expected


def test_tokens_drop_stopwords_and_stem():
    assert tokens("Use when parsing the Tests", DEFAULT_STOPWORDS) == {"pars", "test"}


def test_tokens_normalise_case_and_punctuation():
    a = tokens("Parse-the LEDGER, files!", DEFAULT_STOPWORDS)
    b = tokens("ledger files parse", DEFAULT_STOPWORDS)
    assert a == b


def test_jaccard_edges():
    assert jaccard(frozenset(), frozenset({"a"})) == 0.0
    assert jaccard(frozenset({"a", "b"}), frozenset({"a", "b"})) == 1.0
    assert jaccard(frozenset({"a", "b"}), frozenset({"b", "c"})) == pytest.approx(1 / 3)


def test_slugify_matches_github_style():
    assert slugify("Hello, World! v2") == "hello-world-v2"


def test_anchors_dedupe_and_ignore_fenced_headings():
    text = "# A\n## A\n```\n# not a heading\n```\n## B c\n"
    assert anchors(text) == {"a", "a-1", "b-c"}


def test_link_targets_skip_code_and_include_reference_links():
    text = "[x](a.md) `[y](b.md)`\n```\n[z](c.md)\n```\n[ref]: d.md\n![img](e.png \"t\")\n"
    assert sorted(link_targets(text)) == ["a.md", "d.md", "e.png"]
