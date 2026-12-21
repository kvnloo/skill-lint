"""unittest-style fixture suite for the checks (also collected by pytest)."""
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from helpers import EMAIL, GOOD_BODY, HOME_PATH, KEY_HEADER, LINUX_HOME, TOKEN, make_skill, rules, skill_text
from skill_lint import Config, lint_tree
from skill_lint.config import from_mapping


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve() / "skills"
        self.root.mkdir()

    def lint(self, cfg=None):
        return lint_tree(self.root, cfg)


class FrontmatterTests(Base):
    def test_clean_skill_has_no_issues(self):
        make_skill(self.root, "alpha-tool", desc="Use when alpha. Do it.")
        self.assertEqual(self.lint(), [])

    def test_missing_frontmatter(self):
        make_skill(self.root, "alpha", text="# no frontmatter\n")
        self.assertEqual(rules(self.lint()), {"frontmatter"})

    def test_bom_and_leading_blank_fail(self):
        make_skill(self.root, "alpha", text="\ufeff" + skill_text("alpha"))
        make_skill(self.root, "beta", text="\n" + skill_text("beta"))
        issues = [i for i in self.lint() if i.rule == "frontmatter"]
        self.assertEqual({i.skill for i in issues}, {"alpha", "beta"})

    def test_name_must_match_folder(self):
        make_skill(self.root, "alpha", text=skill_text("other"))
        self.assertIn("name", rules(self.lint()))

    def test_bad_name_charset(self):
        make_skill(self.root, "Bad_Name", text=skill_text("Bad_Name"))
        self.assertIn("name", rules(self.lint()))

    def test_missing_description_and_name(self):
        make_skill(self.root, "alpha", text="---\nversion: 1\n---\n\nbody\n")
        msgs = [i.message for i in self.lint() if i.rule == "frontmatter"]
        self.assertEqual(len(msgs), 2)

    def test_unquoted_colon_in_description(self):
        make_skill(self.root, "alpha", desc="Use when a: b.")
        self.assertIn("description", rules(self.lint()))
        make_skill(self.root, "beta", desc='"Use when a: b."')
        self.assertEqual([i for i in self.lint() if i.skill == "beta"], [])

    def test_description_limit_is_configurable(self):
        make_skill(self.root, "alpha", desc="x" * 61)
        self.assertIn("description", rules(self.lint()))
        self.assertEqual(self.lint(replace(Config(), max_description=100)), [])

    def test_description_prefix_and_period_are_opt_in(self):
        make_skill(self.root, "alpha", desc="Hello there")
        self.assertEqual(self.lint(), [])
        cfg = replace(Config(), description_prefix="Use when ", description_period=True)
        self.assertEqual(len([i for i in self.lint(cfg) if i.rule == "description"]), 2)

    def test_empty_body(self):
        make_skill(self.root, "alpha", text="---\nname: alpha\ndescription: d\n---\n\n")
        self.assertIn("body", rules(self.lint()))

    def test_duplicate_names_across_categories(self):
        make_skill(self.root, "alpha", category="one")
        make_skill(self.root, "alpha", category="two")
        self.assertIn("duplicate", rules(self.lint()))


class SizeTests(Base):
    def test_line_limit(self):
        make_skill(self.root, "alpha", body="x\n" * 200)
        self.assertIn("size", rules(self.lint()))
        self.assertNotIn("size", rules(self.lint(replace(Config(), max_lines=500))))

    def test_char_limit(self):
        make_skill(self.root, "alpha", body="y" * 9000 + "\n")
        self.assertIn("size", rules(self.lint()))
        self.assertNotIn("size", rules(self.lint(replace(Config(), max_chars=20000))))

    def test_exactly_at_limit_passes(self):
        text = skill_text("alpha")
        make_skill(self.root, "alpha", text=text)
        n = len(text.splitlines())
        self.assertEqual(self.lint(replace(Config(), max_lines=n, max_chars=len(text))), [])
        self.assertIn("size", rules(self.lint(replace(Config(), max_lines=n - 1))))


class OverlapTests(Base):
    def test_near_duplicate_descriptions_flagged(self):
        make_skill(self.root, "alpha-one", desc="Use when profiling slow queries. Plan indexes.")
        make_skill(self.root, "beta-two", desc="Use when profiling slow queries. Plan indexes!")
        self.assertIn("overlap", rules(self.lint()))

    def test_stemming_and_stopwords_normalise(self):
        make_skill(self.root, "alpha-one", desc="Use when profiling the slow tests.")
        make_skill(self.root, "beta-two", desc="When profiled, slow test.")
        self.assertIn("overlap", rules(self.lint()))

    def test_distinct_skills_pass(self):
        make_skill(self.root, "alpha-one", desc="Use when profiling slow queries.")
        make_skill(self.root, "beta-two", desc="Use when drafting release notes.")
        self.assertEqual(self.lint(), [])

    def test_similar_names_alone_are_not_enough_below_pair_threshold(self):
        make_skill(self.root, "ledger-audit", desc="Use when reconciling invoices.")
        make_skill(self.root, "ledger-render", desc="Use when plotting charts.")
        self.assertNotIn("overlap", rules(self.lint()))

    def test_pair_rule_name_half_and_desc_third(self):
        make_skill(self.root, "ledger-audit-tool", desc="Use when reconciling invoices monthly.")
        make_skill(self.root, "ledger-audit-view", desc="Use when reconciling invoices weekly.")
        self.assertIn("overlap", rules(self.lint()))
        cfg = replace(Config(), pair_name_threshold=0.9)
        self.assertNotIn("overlap", rules(self.lint(cfg)))

    def test_overlap_can_be_disabled_and_thresholds_tuned(self):
        make_skill(self.root, "alpha-one", desc="Use when profiling slow queries.")
        make_skill(self.root, "beta-two", desc="Use when profiling slow queries.")
        self.assertIn("overlap", rules(self.lint()))
        self.assertNotIn("overlap", rules(self.lint(replace(Config(), overlap=False))))
        self.assertNotIn("overlap", rules(self.lint(replace(Config(), desc_threshold=1.1, pair_name_threshold=1.1))))

    def test_custom_stopwords(self):
        make_skill(self.root, "alpha-one", desc="Use when zebra quartz.")
        make_skill(self.root, "beta-two", desc="Use when zebra mango.")
        self.assertNotIn("overlap", rules(self.lint()))
        cfg = replace(Config(), stopwords=frozenset({"use", "when", "quartz", "mango"}))
        self.assertIn("overlap", rules(self.lint(cfg)))


class LinkTests(Base):
    def _skill(self, body, refs=None):
        d = make_skill(self.root, "alpha", body=body)
        for rel, text in (refs or {}).items():
            p = d / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        return d

    def test_valid_link_and_anchor(self):
        self._skill("# T\n\n## Setup\n\n[a](references/a.md) [b](references/a.md#deep-dive) [c](#setup)\n",
                    {"references/a.md": "# A\n\n## Deep dive\n"})
        self.assertEqual(self.lint(), [])

    def test_missing_file(self):
        self._skill("[a](references/none.md)\n")
        self.assertEqual(rules(self.lint()), {"link"})

    def test_bad_anchor_in_other_and_same_file(self):
        self._skill("# T\n\n[a](references/a.md#nope) [b](#missing)\n", {"references/a.md": "# A\n"})
        issues = self.lint()
        self.assertEqual([i.rule for i in issues], ["anchor", "anchor"])

    def test_link_escaping_skill_dir_fails(self):
        (self.root / "shared.md").write_text("# S\n", encoding="utf-8")
        self._skill("[s](../shared.md)\n")
        self.assertIn("escapes", self.lint()[0].message)

    def test_links_in_references_are_checked(self):
        self._skill(GOOD_BODY, {"references/a.md": "[x](gone.md)\n"})
        issues = self.lint()
        self.assertEqual(rules(issues), {"link"})
        self.assertTrue(issues[0].skill.endswith("a.md"))

    def test_external_and_code_links_ignored(self):
        self._skill("[w](https://example.com/x) [m](tel:12345) `[c](nope.md)`\n```\n[d](nope.md)\n```\n")
        self.assertEqual(self.lint(), [])


class PrivacyTests(Base):
    def test_home_path_ignores_repo_subdirs_named_home(self):
        d = make_skill(self.root, "alpha", body=f"{GOOD_BODY}\nrun ~/work/repos/{'ho' + 'me'}/tools/x.py\n")
        self.assertEqual([i for i in self.lint() if i.rule == "privacy"], [])
        self.assertTrue(d.exists())

    def test_builtin_patterns_report_name_and_line_not_text(self):
        body = f"{GOOD_BODY}\npath {HOME_PATH}\nlinux {LINUX_HOME}\nmail {EMAIL}\ntok {TOKEN}\n{KEY_HEADER}\n"
        d = make_skill(self.root, "alpha", body=body)
        (d / "notes.txt").write_text(f"see {HOME_PATH}\n", encoding="utf-8")
        issues = [i for i in self.lint() if i.rule == "privacy"]
        names = {i.message.split(" at ")[0] for i in issues}
        self.assertEqual(names, {"home-path", "email", "github-token", "private-key"})
        for i in issues:
            for secret in (HOME_PATH, LINUX_HOME, EMAIL, TOKEN):
                self.assertNotIn(secret, str(i))
        self.assertTrue(any(i.skill.endswith("notes.txt") for i in issues))

    def test_custom_pattern_built_from_fragments(self):
        make_skill(self.root, "alpha", body=GOOD_BODY + "mentions ACME-" + "1234\n")
        cfg = Config(privacy_patterns={"ticket": "ACME-" + r"\d+"})
        self.assertEqual([i.message for i in self.lint(cfg) if i.rule == "privacy"], ["ticket at line 11"])

    def test_defaults_can_be_disabled(self):
        make_skill(self.root, "alpha", body=GOOD_BODY + f"{HOME_PATH}\n")
        self.assertEqual(self.lint(replace(Config(), privacy_defaults=False)), [])

    def test_unscanned_suffix_ignored(self):
        d = make_skill(self.root, "alpha")
        (d / "blob.bin").write_text(HOME_PATH, encoding="utf-8")
        self.assertEqual(self.lint(), [])


class ConfigTests(unittest.TestCase):
    def test_unknown_key_rejected(self):
        with self.assertRaises(ValueError):
            from_mapping({"max_line": 3})

    def test_bad_regex_rejected_at_load(self):
        with self.assertRaises(Exception):
            from_mapping({"privacy_patterns": {"x": "("}})

    def test_lists_become_tuples(self):
        cfg = from_mapping({"allowed_roots": ["/a"], "max_lines": 5, "stopwords": ["The"]})
        self.assertEqual((cfg.allowed_roots, cfg.max_lines, cfg.stopwords), (("/a",), 5, frozenset({"the"})))


if __name__ == "__main__":
    unittest.main()
