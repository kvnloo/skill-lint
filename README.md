# skill-lint

A stdlib-only linter for agent skill directories (folders holding a `SKILL.md`). Python 3.11+, no dependencies.

```bash
pip install .            # or: python3 -m skill_lint <dir> with PYTHONPATH=src
skill-lint path/to/skills
```

Exit codes: `0` clean, `1` issues found, `2` usage or config error.

## Checks

| Rule | What it enforces |
|---|---|
| `frontmatter` | `---` opens at byte 0 (no BOM, no blank line) and closes; required fields present |
| `name` | matches the folder; lowercase letters, digits, single hyphens; max 64 |
| `description` | max length; unquoted `:` rejected; optional required prefix and trailing period |
| `body` | not empty |
| `size` | max lines and max characters for `SKILL.md` |
| `overlap` | stopword-filtered, stemmed Jaccard similarity of names and descriptions between skills |
| `link` / `anchor` | relative links and `#anchors` in every `.md` resolve and stay inside the skill directory |
| `symlink` | symlinked skills and files resolve inside the linted root or an allowed root; broken links and loops are reported |
| `privacy` | regex scan of text files; reports pattern name and `file:line`, never the matched text |
| `duplicate` | one skill name in two places |

Symlinked skill directories are followed once. A skill reached twice through links is linted once.

## Configuration

Defaults: 150 lines, 8000 characters, 60-character description. Override with flags or a TOML file
(`skill-lint.toml` in the linted root is picked up automatically; `--config FILE` names another).

```toml
max_lines = 200
max_chars = 12000
max_description = 90
description_prefix = "Use when "
description_period = true
overlap = true
name_threshold = 0.6        # flag when name similarity >= this
desc_threshold = 0.6        # or description similarity >= this
pair_name_threshold = 0.5   # or both of these
pair_desc_threshold = 0.3
allowed_roots = ["/srv/shared-skills"]   # symlinks may resolve here too
privacy_defaults = true     # built-in home-path, key, token and email patterns

[privacy_patterns]
ticket = "PROJ-\\d+"
```

Flags: `--max-lines`, `--max-chars`, `--max-description`, `--description-prefix`, `--description-period`,
`--no-overlap`, `--privacy-pattern NAME=REGEX`, `--no-default-privacy`, `--allow-root DIR`, `--json`.

## Library

```python
from skill_lint import Config, lint_tree
issues = lint_tree("skills", Config(max_lines=200))
for i in issues:
    print(i.skill, i.rule, i.message)
```

## Develop

```bash
uv run --with pytest python -m pytest -q
python3 -m unittest discover -s tests -p "test_lint.py"; python3 -m unittest discover -s tests -p "test_symlinks.py"   # stdlib-only subset
```

## Scope

skill-lint ships no built-in policy beyond the configurable defaults above. Put your own rules in a config file.

MIT licensed.
