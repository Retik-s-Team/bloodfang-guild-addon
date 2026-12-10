#!/usr/bin/env python3
"""Tests for scripts/ci/changelog_version.py, the addon version from CHANGELOG.md. Standard library only:
`python3 tests/changelog_version_test.py`.

The tag lookup is injected, so nothing here talks to git or GitHub.
"""
import importlib.util
import io
import pathlib
import tempfile
import unittest

spec = importlib.util.spec_from_file_location(
    "changelog_version", pathlib.Path(__file__).resolve().parent.parent / "scripts/ci/changelog_version.py")
cv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cv)

PREAMBLE = "# Addon changelog\n\nThe release version is the top heading below.\n\n"


def changelog(*headings):
    return PREAMBLE + "".join(f"{h}\n\n- a change\n\n" for h in headings)


def no_tags(tag):
    return False


def tags(*names):
    return lambda tag: tag in names


class TopVersion(unittest.TestCase):
    def test_a_dated_heading(self):
        self.assertEqual(cv.top_version(changelog("## 0.3.4 (Dec 10, 2026)")), "0.3.4")
        self.assertEqual(cv.top_version(changelog("## 10.20.30 (Jan 1, 2027)")), "10.20.30")
        self.assertEqual(cv.top_version("## 1.2.3 (2026-12-10)  \r\n- x\r\n"), "1.2.3")

    def test_unreleased_is_refused_in_any_case(self):
        for word in ("unreleased", "Unreleased", "UNRELEASED", " unreleased "):
            with self.assertRaises(cv.ChangelogError, msg=word) as e:
                cv.top_version(changelog(f"## 0.3.5 ({word})"))
            self.assertIn("'## X.Y.Z (Mon D, YYYY)'", str(e.exception))
            self.assertIn(f"found '## 0.3.5 ({word})'", str(e.exception))

    def test_no_heading(self):
        for text in ("", "# Addon changelog\n\nNothing yet.\n", "### 0.3.4 (Dec 10, 2026)\n"):
            with self.assertRaises(cv.ChangelogError, msg=text) as e:
                cv.top_version(text)
            self.assertIn("no '## ' heading", str(e.exception))

    def test_first_heading_not_a_version(self):
        for heading in ("## Unreleased", "## 0.3.5", "## 0.3.5 ()", "## 0.3.5(Dec 10, 2026)", "##0.3.5 (Dec 10, 2026)",
                        "## Next (Dec 10, 2026)"):
            text = changelog(heading, "## 0.3.4 (Dec 10, 2026)")
            if not heading.startswith("## "):
                text = PREAMBLE + heading + "\n"
            with self.assertRaises(cv.ChangelogError, msg=heading):
                cv.top_version(text)

    def test_four_parts_or_a_v_prefix_are_refused(self):
        for heading in ("## 0.3.4.1 (Dec 10, 2026)", "## v0.3.4 (Dec 10, 2026)", "## 0.3 (Dec 10, 2026)",
                        "## addon-v0.3.4 (Dec 10, 2026)", "## 0.3.x (Dec 10, 2026)"):
            with self.assertRaises(cv.ChangelogError, msg=heading) as e:
                cv.top_version(changelog(heading))
            self.assertIn(heading, str(e.exception))

    def test_prose_and_blank_lines_before_the_first_heading(self):
        text = "\n\n# Addon changelog\n\nSome prose.\n#### not this\n\n## 1.0.0 (Feb 2, 2027)\n- x\n"
        self.assertEqual(cv.top_version(text), "1.0.0")

    def test_only_the_top_heading_counts(self):
        self.assertEqual(cv.top_version(changelog("## 0.3.5 (Dec 11, 2026)", "## 0.3.4 (Dec 10, 2026)", "## 0.3.2")), "0.3.5")
        # A good older heading below doesn't rescue a bad top one.
        with self.assertRaises(cv.ChangelogError):
            cv.top_version(changelog("## 0.3.5 (unreleased)", "## 0.3.4 (Dec 10, 2026)"))

    def test_the_real_changelog_parses(self):
        text = (pathlib.Path(__file__).resolve().parent.parent / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertRegex(cv.top_version(text), r"^\d+\.\d+\.\d+$")


class Untagged(unittest.TestCase):
    def test_tag_missing_passes(self):
        self.assertEqual(cv.check_untagged("0.3.5", tags("addon-v0.3.4")), "addon-v0.3.5")

    def test_tag_exists_fails(self):
        with self.assertRaises(cv.TaggedError) as e:
            cv.check_untagged("0.3.4", tags("addon-v0.3.4"))
        self.assertIn("addon-v0.3.4 already exists", str(e.exception))
        self.assertIn("version 0.3.4 has been released", str(e.exception))

    def test_the_lookup_gets_the_full_tag_name(self):
        asked = []
        cv.check_untagged("1.2.3", lambda tag: asked.append(tag) or False)
        self.assertEqual(asked, ["addon-v1.2.3"])


class Section(unittest.TestCase):
    def test_dated_and_undated_sections(self):
        text = changelog("## 0.3.4 (Dec 10, 2026)", "## 0.3.2")
        self.assertEqual(cv.section(text, "0.3.4"), "- a change")
        self.assertEqual(cv.section(text, "0.3.2"), "- a change")

    def test_missing_or_empty_section(self):
        with self.assertRaises(cv.ChangelogError):
            cv.section(changelog("## 0.3.4 (Dec 10, 2026)"), "0.3.5")
        with self.assertRaises(cv.ChangelogError):
            cv.section(changelog("## 0.3.4 (Dec 10, 2026)"), "0.3")  # a prefix isn't the section
        with self.assertRaises(cv.ChangelogError):
            cv.section(PREAMBLE + "## 0.3.5 (Dec 11, 2026)\n\n## 0.3.4 (Dec 10, 2026)\n- x\n", "0.3.5")


class Cli(unittest.TestCase):
    def run_main(self, text, *args, tag_exists=no_tags):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "CHANGELOG.md"
            path.write_text(text, encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            code = cv.main([*args, str(path)], tag_exists=tag_exists, out=out, err=err)
            return code, out.getvalue(), err.getvalue()

    def test_prints_the_version(self):
        self.assertEqual(self.run_main(changelog("## 0.3.4 (Dec 10, 2026)")), (0, "0.3.4\n", ""))

    def test_a_bad_heading_exits_1_on_stderr(self):
        code, out, err = self.run_main(changelog("## 0.3.5 (unreleased)"))
        self.assertEqual((code, out), (1, ""))
        self.assertIn("found '## 0.3.5 (unreleased)'", err)

    def test_check_untagged(self):
        text = changelog("## 0.3.4 (Dec 10, 2026)")
        self.assertEqual(self.run_main(text, "--check-untagged", tag_exists=tags("addon-v0.3.3")), (0, "0.3.4\n", ""))
        code, out, err = self.run_main(text, "--check-untagged", tag_exists=tags("addon-v0.3.4"))
        self.assertEqual((code, out), (3, ""))
        self.assertIn("addon-v0.3.4 already exists", err)
        # A bad heading is reported before any lookup.
        self.assertEqual(self.run_main(changelog("## Unreleased"), "--check-untagged", tag_exists=None)[0], 1)

    def test_a_failed_lookup_exits_4(self):
        def broken(tag):
            raise cv.LookupFailed("git ls-remote origin refs/tags/addon-v0.3.4 failed: no network")
        code, out, err = self.run_main(changelog("## 0.3.4 (Dec 10, 2026)"), "--check-untagged", tag_exists=broken)
        self.assertEqual((code, out), (4, ""))
        self.assertIn("no network", err)

    def test_section_mode(self):
        text = changelog("## 0.3.4 (Dec 10, 2026)")
        self.assertEqual(self.run_main(text, "--section", "0.3.4"), (0, "0.3.4\n", ""))
        self.assertEqual(self.run_main(text, "--section", "0.3.5")[0], 1)

    def test_a_missing_file(self):
        err = io.StringIO()
        self.assertEqual(cv.main(["/nonexistent/CHANGELOG.md"], tag_exists=no_tags, out=io.StringIO(), err=err), 1)
        self.assertIn("cannot read", err.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=1)
