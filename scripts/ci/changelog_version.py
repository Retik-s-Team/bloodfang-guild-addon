#!/usr/bin/env python3
"""The addon's release version: the top heading of CHANGELOG.md. Standard library only.

    python3 scripts/ci/changelog_version.py [--check-untagged] [CHANGELOG.md]
    python3 scripts/ci/changelog_version.py --section X.Y.Z [CHANGELOG.md]

Prints the version (X.Y.Z) of the first line that starts with "## ". That line must read '## X.Y.Z (Mon D, YYYY)': a
three-part version and a date, never "(unreleased)", since merging to main publishes whatever it names (addon-publish.yml).
  --check-untagged  also fails when the tag addon-v<version> already exists on origin (`git ls-remote`), so a PR that
                    changes the addon must bring a new version. ci.yml's `version` job and addon-publish.yml run this.
  --section X.Y.Z   fails unless CHANGELOG.md has a non-empty '## X.Y.Z' section (the CurseForge notes). addon-release.yml
                    runs it before it publishes, so a missing section stops the run before the GitHub release, not after.
Exit status: 0 fine; 1 the heading or section isn't usable; 3 the tag already exists; 4 the tag lookup failed; 2 usage.
Messages go to stderr, one line each, so a workflow can put them in a notice or an error annotation as they are.
"""
import argparse
import pathlib
import re
import subprocess
import sys

HEADING = re.compile(r"^## (\d+\.\d+\.\d+) \((.+)\)\s*$")
EXPECTED = "'## X.Y.Z (Mon D, YYYY)'"
TAG_PREFIX = "addon-v"
EXIT_HEADING, EXIT_TAGGED, EXIT_LOOKUP = 1, 3, 4


class ChangelogError(ValueError):
    """CHANGELOG.md doesn't name a releasable version (exit 1)."""


class TaggedError(ValueError):
    """The version's tag already exists (exit 3)."""


class LookupFailed(RuntimeError):
    """The tag lookup itself failed (exit 4): not an answer either way."""


def top_heading(text):
    """The first line starting with '## ' (a '### ' line doesn't), or None."""
    return next((line for line in text.splitlines() if line.startswith("## ")), None)


def top_version(text):
    """The version the top heading names. Raises ChangelogError when it isn't a dated '## X.Y.Z (...)' heading."""
    heading = top_heading(text)
    if heading is None:
        raise ChangelogError(f"CHANGELOG.md has no '## ' heading; its top heading must be {EXPECTED}")
    m = HEADING.match(heading)
    if not m or m.group(2).strip().lower() == "unreleased":
        raise ChangelogError(f"CHANGELOG.md's top heading must be {EXPECTED}; found {heading.strip()!r}")
    return m.group(1)


def tag_name(version):
    return f"{TAG_PREFIX}{version}"


def remote_tag_exists(tag, remote="origin"):
    """Asks the remote, not the clone: a shallow CI checkout has no tags of its own."""
    ref = f"refs/tags/{tag}"
    try:
        r = subprocess.run(["git", "ls-remote", "--tags", remote, ref], capture_output=True, text=True, timeout=60, check=True)
    except (OSError, subprocess.SubprocessError) as e:
        detail = (getattr(e, "stderr", "") or "").strip().splitlines()
        raise LookupFailed(f"git ls-remote {remote} {ref} failed: {detail[0] if detail else e}") from e
    return any(line.split("\t")[-1] in (ref, ref + "^{}") for line in r.stdout.splitlines())


def check_untagged(version, tag_exists=remote_tag_exists):
    """Raises TaggedError when addon-v<version> exists. `tag_exists(tag) -> bool` is injectable for tests."""
    tag = tag_name(version)
    if tag_exists(tag):
        raise TaggedError(f"tag {tag} already exists: version {version} has been released")
    return tag


def section(text, version):
    """The notes under '## <version>' (with or without a date) up to the next '## '. Same rule as the CurseForge step."""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if re.match(rf"## {re.escape(version)}(\s|$)", line)), None)
    if start is None:
        raise ChangelogError(f"CHANGELOG.md has no '## {version}' section")
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    notes = "\n".join(lines[start + 1:end]).strip()
    if not notes:
        raise ChangelogError(f"the '## {version}' section of CHANGELOG.md is empty")
    return notes


def main(argv=None, tag_exists=remote_tag_exists, out=sys.stdout, err=sys.stderr):
    p = argparse.ArgumentParser(description="Print the addon version from CHANGELOG.md's top heading.")
    p.add_argument("changelog", nargs="?", default="CHANGELOG.md")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--check-untagged", action="store_true", help="also fail when tag addon-v<version> exists")
    mode.add_argument("--section", metavar="X.Y.Z", help="check that this version has a non-empty section")
    args = p.parse_args(argv)
    try:
        text = pathlib.Path(args.changelog).read_text(encoding="utf-8")
    except OSError as e:
        print(f"cannot read {args.changelog}: {e.strerror or e}", file=err)
        return EXIT_HEADING
    try:
        if args.section is not None:
            section(text, args.section)
            print(args.section, file=out)
            return 0
        version = top_version(text)
        if args.check_untagged:
            check_untagged(version, tag_exists)
    except ChangelogError as e:
        print(e, file=err)
        return EXIT_HEADING
    except TaggedError as e:
        print(e, file=err)
        return EXIT_TAGGED
    except LookupFailed as e:
        print(e, file=err)
        return EXIT_LOOKUP
    print(version, file=out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
