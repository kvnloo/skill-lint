"""Stdlib-only linter for agent skill directories."""
from .config import Config, load_config
from .lint import Issue, lint_tree

__all__ = ["Config", "Issue", "lint_tree", "load_config"]
__version__ = "0.1.0"
