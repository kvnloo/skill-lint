import json
import subprocess
import sys

import pytest

from helpers import HOME_PATH, SRC, make_skill, skill_text
from skill_lint.cli import main


def test_clean_tree_exits_zero(tmp_path, capsys):
    make_skill(tmp_path, "alpha")
    assert main([str(tmp_path)]) == 0
    assert "0 issue(s)" in capsys.readouterr().out


def test_failure_exits_one_and_prints_issue(tmp_path, capsys):
    make_skill(tmp_path, "alpha", text="no frontmatter\n")
    assert main([str(tmp_path)]) == 1
    assert "[frontmatter]" in capsys.readouterr().out


def test_json_output(tmp_path, capsys):
    make_skill(tmp_path, "alpha", desc="x" * 70)
    assert main([str(tmp_path), "--json"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert data[0]["rule"] == "description"


def test_flags_override_limits(tmp_path):
    make_skill(tmp_path, "alpha", desc="x" * 70)
    assert main([str(tmp_path), "--max-description", "80"]) == 0
    assert main([str(tmp_path), "--max-lines", "2"]) == 1


def test_prefix_flag(tmp_path):
    make_skill(tmp_path, "alpha", desc="Hello there")
    assert main([str(tmp_path), "--description-prefix", "Use when "]) == 1


def test_privacy_flags(tmp_path, capsys):
    make_skill(tmp_path, "alpha", body="# T\n\nsee " + "ACME-" + "77\n")
    assert main([str(tmp_path), "--privacy-pattern", "ticket=ACME-" + r"\d+"]) == 1
    assert "ticket" in capsys.readouterr().out
    capsys.readouterr()


def test_default_privacy_can_be_switched_off(tmp_path):
    make_skill(tmp_path, "alpha", body=f"# T\n\n{HOME_PATH}\n")
    assert main([str(tmp_path)]) == 1
    assert main([str(tmp_path), "--no-default-privacy"]) == 0


def test_config_file_autodiscovered(tmp_path):
    make_skill(tmp_path, "alpha", desc="x" * 70)
    assert main([str(tmp_path)]) == 1
    (tmp_path / "skill-lint.toml").write_text("max_description = 100\n", encoding="utf-8")
    assert main([str(tmp_path)]) == 0


def test_config_table_and_privacy_patterns(tmp_path):
    make_skill(tmp_path, "alpha", body="# T\n\nsee " + "ACME-" + "5\n")
    cfg = tmp_path / "c.toml"
    cfg.write_text('[skill_lint]\n[skill_lint.privacy_patterns]\nticket = "ACME-\\\\d+"\n', encoding="utf-8")
    assert main([str(tmp_path), "--config", str(cfg)]) == 1


@pytest.mark.parametrize("argv", [["--privacy-pattern", "noequals"], ["--privacy-pattern", "x=("]])
def test_bad_privacy_arg_is_usage_error(tmp_path, argv, capsys):
    assert main([str(tmp_path), *argv]) == 2


def test_missing_dir_and_bad_config_are_usage_errors(tmp_path):
    assert main([str(tmp_path / "nope")]) == 2
    (tmp_path / "bad.toml").write_text("bogus_key = 1\n", encoding="utf-8")
    assert main([str(tmp_path), "--config", str(tmp_path / "bad.toml")]) == 2


def test_module_entrypoint(tmp_path):
    make_skill(tmp_path, "alpha", text=skill_text("alpha"))
    r = subprocess.run([sys.executable, "-m", "skill_lint", str(tmp_path)], capture_output=True, text=True,
                       env={"PYTHONPATH": str(SRC), "PATH": ""})
    assert r.returncode == 0, r.stderr
    assert "0 issue(s)" in r.stdout
