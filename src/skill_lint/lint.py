"""Discovery and checks. Every check returns Issues; nothing here prints or exits."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from .config import Config
from .text import NAME_RE, anchors, is_quoted, jaccard, link_targets, parse_frontmatter, tokens, unquote

_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")


@dataclass(frozen=True)
class Issue:
    skill: str
    rule: str
    message: str

    def __str__(self) -> str:
        return f"{self.skill}: [{self.rule}] {self.message}"


@dataclass
class Skill:
    path: Path  # as discovered (may be a symlink)
    rel: str
    text: str
    name: str = ""
    description: str = ""
    desc_raw: str = ""
    fields: dict[str, str] = field(default_factory=dict)
    body: str = ""
    has_frontmatter: bool = False


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _inside(path: Path, roots: list[Path]) -> bool:
    return any(path == r or r in path.parents for r in roots)


def discover(root: Path, cfg: Config) -> tuple[list[Path], list[Issue]]:
    """Find skill dirs (a dir holding SKILL.md). Follows symlinked dirs once; guards against loops."""
    found: list[Path] = []
    issues: list[Issue] = []
    seen_real: set[Path] = set()
    ignore = set(cfg.ignore_dirs)

    def walk(d: Path) -> None:
        real = d.resolve()
        if real in seen_real:
            return
        seen_real.add(real)
        if (d / "SKILL.md").is_file():
            found.append(d)
            return
        try:
            entries = sorted(d.iterdir())
        except OSError:
            return
        for e in entries:
            if e.name in ignore:
                continue
            if e.is_symlink() and not e.exists():
                issues.append(Issue(os.path.relpath(e, root), "symlink", "broken or looping symlink"))
            elif e.is_dir():
                walk(e)

    walk(root)
    return found, issues


def check_symlinks(skill: Path, root: Path, cfg: Config) -> list[Issue]:
    """The skill dir and every symlink inside it must resolve inside an allowed root."""
    roots = [root.resolve()] + [Path(r).resolve() for r in cfg.allowed_roots]
    out: list[Issue] = []
    candidates = [skill]
    for dp, dns, fns in os.walk(skill):
        dns[:] = [d for d in dns if d not in cfg.ignore_dirs]
        candidates += [Path(dp) / n for n in dns + fns]
    for p in candidates:
        if not p.is_symlink():
            continue
        shown = os.path.relpath(p, root)
        if not p.exists():
            out.append(Issue(shown, "symlink", "broken or looping symlink"))
        elif not _inside(p.resolve(), roots):
            out.append(Issue(shown, "symlink", "symlink escapes allowed roots"))
    return out


def load_skill(d: Path, root: Path) -> Skill:
    s = Skill(path=d, rel=os.path.relpath(d, root), text=_read(d / "SKILL.md"))
    fm = parse_frontmatter(s.text)
    if fm is None:
        return s
    s.has_frontmatter, s.fields, s.body = True, fm.fields, fm.body
    s.name = unquote(fm.fields.get("name", ""))
    s.desc_raw = fm.fields.get("description", "")
    s.description = unquote(s.desc_raw)
    return s


def check_frontmatter(s: Skill, cfg: Config) -> list[Issue]:
    if not s.has_frontmatter:
        return [Issue(s.rel, "frontmatter", "must open with --- at byte 0 and close with ---")]
    out = []
    for key in cfg.require_fields:
        if not s.fields.get(key, "").strip():
            out.append(Issue(s.rel, "frontmatter", f"missing required field '{key}'"))
    if s.name:
        if s.name != s.path.name:
            out.append(Issue(s.rel, "name", f"'{s.name}' != folder '{s.path.name}'"))
        elif not NAME_RE.match(s.name) or len(s.name) > 64:
            out.append(Issue(s.rel, "name", "use lowercase letters, digits, single hyphens; max 64"))
    if s.desc_raw:
        if ":" in s.desc_raw and not is_quoted(s.desc_raw):
            out.append(Issue(s.rel, "description", "contains ':' and must be quoted"))
        if len(s.description) > cfg.max_description:
            out.append(Issue(s.rel, "description", f"{len(s.description)} chars, max {cfg.max_description}"))
        if cfg.description_prefix and not s.description.startswith(cfg.description_prefix):
            out.append(Issue(s.rel, "description", f"must start with {cfg.description_prefix!r}"))
        if cfg.description_period and not s.description.endswith("."):
            out.append(Issue(s.rel, "description", "must end with a period"))
    if not s.body.strip():
        out.append(Issue(s.rel, "body", "empty"))
    return out


def check_size(s: Skill, cfg: Config) -> list[Issue]:
    lines, chars = len(s.text.splitlines()), len(s.text)
    if lines > cfg.max_lines or chars > cfg.max_chars:
        return [Issue(s.rel, "size", f"{lines} lines / {chars} chars (max {cfg.max_lines} / {cfg.max_chars})")]
    return []


def check_links(s: Skill, cfg: Config) -> list[Issue]:
    """Relative links and #anchors in every .md under the skill must resolve inside the skill dir."""
    pkg = s.path.resolve()
    out: list[Issue] = []
    ignore = set(cfg.ignore_dirs)
    mds = sorted(p for p in s.path.rglob("*.md") if not (set(p.relative_to(s.path).parts) & ignore))
    for md in mds:
        text = _read(md)
        where = os.path.relpath(md, s.path.parent)
        for target in link_targets(text):
            if _SCHEME.match(target) or target.startswith("//"):
                continue
            raw, _, anchor = target.partition("#")
            resolved = md.resolve() if not raw else (md.parent / raw).resolve()
            if not resolved.exists():
                out.append(Issue(where, "link", f"{target} does not exist"))
                continue
            if resolved != pkg and pkg not in resolved.parents:
                out.append(Issue(where, "link", f"{target} escapes the skill directory"))
                continue
            if anchor and resolved.suffix == ".md" and anchor.lower() not in anchors(_read(resolved)):
                out.append(Issue(where, "anchor", f"{target}: no such heading"))
    return out


def check_privacy(s: Skill, cfg: Config) -> list[Issue]:
    """Report pattern name + file:line only. The matched text is never echoed."""
    pats = cfg.privacy()
    if not pats:
        return []
    out: list[Issue] = []
    for dp, dns, fns in os.walk(s.path):
        dns[:] = [d for d in dns if d not in cfg.ignore_dirs]
        for fn in sorted(fns):
            f = Path(dp) / fn
            if not fn.endswith(cfg.scan_suffixes) or not f.is_file():
                continue
            for i, line in enumerate(_read(f).splitlines(), 1):
                for name, rx in pats.items():
                    if rx.search(line):
                        out.append(Issue(os.path.relpath(f, s.path.parent), "privacy", f"{name} at line {i}"))
    return out


def overlap_hit(a: Skill, b: Skill, cfg: Config) -> tuple[bool, float, float]:
    sw = cfg.stopwords
    n = jaccard(tokens(a.name.replace("-", " "), sw), tokens(b.name.replace("-", " "), sw))
    d = jaccard(tokens(a.description, sw), tokens(b.description, sw))
    hit = n >= cfg.name_threshold or d >= cfg.desc_threshold or (
        n >= cfg.pair_name_threshold and d >= cfg.pair_desc_threshold)
    return hit, n, d


def check_overlap(skills: list[Skill], cfg: Config) -> list[Issue]:
    if not cfg.overlap:
        return []
    out = []
    named = [s for s in skills if s.has_frontmatter and s.name]
    for i, a in enumerate(named):
        for b in named[i + 1:]:
            hit, n, d = overlap_hit(a, b, cfg)
            if hit:
                out.append(Issue(a.rel, "overlap", f"overlaps '{b.rel}' (name {n:.2f}, description {d:.2f})"))
    return out


def lint_tree(root: str | Path, cfg: Config | None = None) -> list[Issue]:
    cfg = cfg or Config()
    root = Path(root)
    dirs, issues = discover(root, cfg)
    skills = []
    names: dict[str, list[str]] = {}
    for d in dirs:
        issues += check_symlinks(d, root, cfg)
        s = load_skill(d, root)
        skills.append(s)
        issues += check_frontmatter(s, cfg) + check_size(s, cfg) + check_links(s, cfg) + check_privacy(s, cfg)
        names.setdefault(d.name, []).append(s.rel)
    issues += check_overlap(skills, cfg)
    for n, where in names.items():
        if len(where) > 1:
            issues.append(Issue(n, "duplicate", f"name used by {', '.join(where)}"))
    return issues
