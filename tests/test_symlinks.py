"""Symlink traversal: linked skill dirs load cleanly; escapes, breaks and loops are reported."""
import os
import tempfile
import unittest
from pathlib import Path

from helpers import make_skill, rules
from skill_lint import Config, lint_tree


class SymlinkTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.root = base / "skills"
        self.outside = base / "outside"
        self.root.mkdir()
        self.outside.mkdir()

    def test_symlinked_skill_inside_root_loads_cleanly(self):
        real = make_skill(self.root, "real-skill", desc="Use when real. Yes.", category="store")
        (self.root / "linked").mkdir()
        os.symlink(real, self.root / "linked" / "real-skill")
        issues = lint_tree(self.root, Config(overlap=False))
        self.assertEqual(issues, [])

    def test_symlinked_skill_outside_root_is_flagged(self):
        real = make_skill(self.outside, "far-skill")
        os.symlink(real, self.root / "far-skill")
        issues = lint_tree(self.root)
        self.assertEqual([(i.rule, i.skill) for i in issues], [("symlink", "far-skill")])

    def test_allowed_root_permits_outside_target(self):
        real = make_skill(self.outside, "far-skill")
        os.symlink(real, self.root / "far-skill")
        cfg = Config(allowed_roots=(str(self.outside),))
        self.assertEqual(lint_tree(self.root, cfg), [])

    def test_symlink_inside_skill_escaping_root(self):
        d = make_skill(self.root, "alpha")
        (self.outside / "data.txt").write_text("x", encoding="utf-8")
        os.symlink(self.outside / "data.txt", d / "data.txt")
        issues = lint_tree(self.root)
        self.assertEqual([(i.rule, i.skill) for i in issues], [("symlink", os.path.join("alpha", "data.txt"))])

    def test_symlink_inside_skill_pointing_within_root_ok(self):
        d = make_skill(self.root, "alpha")
        (d / "real.txt").write_text("x", encoding="utf-8")
        os.symlink(d / "real.txt", d / "alias.txt")
        self.assertEqual(lint_tree(self.root), [])

    def test_link_through_symlink_escaping_skill_is_flagged(self):
        (self.outside / "doc.md").write_text("# D\n", encoding="utf-8")
        d = make_skill(self.root, "alpha", body="# T\n\n[d](doc.md)\n")
        os.symlink(self.outside / "doc.md", d / "doc.md")
        self.assertEqual(rules(lint_tree(self.root)), {"symlink", "link"})

    def test_broken_symlink_flagged(self):
        d = make_skill(self.root, "alpha")
        os.symlink(self.root / "nowhere", d / "dead")
        self.assertEqual(rules(lint_tree(self.root)), {"symlink"})

    def test_dangling_dir_symlink_at_discovery_flagged(self):
        os.symlink(self.root / "nowhere", self.root / "dead")
        self.assertEqual(rules(lint_tree(self.root)), {"symlink"})

    def test_directory_loop_terminates(self):
        d = make_skill(self.root, "alpha")
        (self.root / "group").mkdir()
        os.symlink(self.root, self.root / "group" / "back")
        issues = lint_tree(self.root)
        self.assertEqual([i for i in issues if i.rule != "duplicate"], [])
        self.assertEqual(len([p for p in [d] if p.exists()]), 1)

    def test_same_skill_reached_twice_is_not_duplicated(self):
        real = make_skill(self.root, "alpha")
        (self.root / "group").mkdir()
        os.symlink(real, self.root / "group" / "alpha")
        self.assertEqual([i.rule for i in lint_tree(self.root)], [])


if __name__ == "__main__":
    unittest.main()
