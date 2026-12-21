"""Linter configuration: one frozen dataclass, optional TOML file overlay."""
from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field, fields, replace
from pathlib import Path

CONFIG_NAME = "skill-lint.toml"

# Built from fragments so this file never contains a literal match for itself.
_J = "".join
DEFAULT_PRIVACY: dict[str, str] = {
    "home-path": _J([r"(?<![\w.~-])(?:/Us", r"ers/[A-Za-z0-9._-]+|/ho", r"me/[A-Za-z0-9._-]+)"]),
    "private-key": _J([r"-----BE", r"GIN [A-Z ]*PRIV", r"ATE KEY"]),
    "github-token": _J([r"gh[pousr]", r"_[A-Za-z0-9]{20,}"]),
    "aws-key-id": _J([r"AK", r"IA[0-9A-Z]{16}"]),
    "email": r"[\w.+-]+@[\w-]+\.[A-Za-z]{2,}",
}

DEFAULT_STOPWORDS = frozenset(
    "use when verify test check run the a an and or for with of to in on it its each one do make "
    "keep before after from by is are be them this that into not never only all any new your you "
    "their own via at as first then".split()
)


@dataclass(frozen=True)
class Config:
    max_lines: int = 150
    max_chars: int = 8000
    max_description: int = 60
    description_prefix: str = ""
    description_period: bool = False
    require_fields: tuple[str, ...] = ("name", "description")
    # Overlap: flag a pair when name>=name_threshold or desc>=desc_threshold
    # or (name>=pair_name_threshold and desc>=pair_desc_threshold).
    overlap: bool = True
    name_threshold: float = 0.6
    desc_threshold: float = 0.6
    pair_name_threshold: float = 0.5
    pair_desc_threshold: float = 0.3
    stopwords: frozenset[str] = DEFAULT_STOPWORDS
    scan_suffixes: tuple[str, ...] = (".md", ".py", ".sh", ".txt", ".yaml", ".yml", ".json", ".toml")
    # Privacy patterns: name -> regex. `privacy_defaults` merges the built-ins first.
    privacy_defaults: bool = True
    privacy_patterns: dict[str, str] = field(default_factory=dict)
    # Symlinks may resolve only inside these roots (plus the linted root itself).
    allowed_roots: tuple[str, ...] = ()
    ignore_dirs: tuple[str, ...] = (".git", "__pycache__", "node_modules", ".pytest_cache")

    def privacy(self) -> dict[str, re.Pattern[str]]:
        merged = dict(DEFAULT_PRIVACY) if self.privacy_defaults else {}
        merged.update(self.privacy_patterns)
        return {k: re.compile(v) for k, v in merged.items()}


_TUPLES = {"require_fields", "scan_suffixes", "allowed_roots", "ignore_dirs"}


def from_mapping(data: dict, base: Config | None = None) -> Config:
    base = base or Config()
    known = {f.name for f in fields(Config)}
    unknown = sorted(set(data) - known)
    if unknown:
        raise ValueError(f"unknown config keys: {', '.join(unknown)}")
    clean = {}
    for k, v in data.items():
        if k in _TUPLES:
            v = tuple(v)
        elif k == "stopwords":
            v = frozenset(w.lower() for w in v)
        elif k == "privacy_patterns":
            v = {**base.privacy_patterns, **dict(v)}
        clean[k] = v
    cfg = replace(base, **clean)
    cfg.privacy()  # compile now so a bad regex fails at load time
    return cfg


def load_config(path: str | Path | None = None, root: str | Path | None = None,
                base: Config | None = None) -> Config:
    """Load `path`, else `<root>/skill-lint.toml` if present, else defaults."""
    if path is None and root is not None and (Path(root) / CONFIG_NAME).is_file():
        path = Path(root) / CONFIG_NAME
    if path is None:
        return base or Config()
    with open(path, "rb") as fh:
        data = tomllib.load(fh)
    return from_mapping(data.get("skill_lint", data), base)
