#!/usr/bin/env python3
"""Rules for this repo's GitHub Actions workflows. Needs PyYAML (CI installs it pinned): `python3 tests/workflows_check.py`.

The ci repo's check-workflow-timeouts can't be called from here (the ci repo is private), so this repo carries the same rule
and the ones that follow from where it runs. Each rule prints one line per problem; the exit status is 1 when any broke.
  R1 every job has timeout-minutes, 1 to 120; the gate jobs (changes, ci-ok, ready) at most 5 (ci AGENTS.md "Timeouts").
  R2 every job runs on a GitHub-hosted runner. This repo is public: the org's self-hosted runners don't serve it (their
     runner group lists only private repos), and a fork PR's code must never reach them. Moving to them is a decision
     for the owner (docs/workflow/05-verification.md section 3); then this rule and ci.yml change together.
  R3 only ci.yml and ready.yml run on pull requests, and no workflow uses pull_request_target: the release workflows
     keep write, id-token and attestation permissions, so they must never run PR code. addon-publish.yml, which calls
     the addon release with those permissions, runs on push to main only (R8), never on a pull request.
  R4 ci-ok needs every other ci.yml job except `ready`, and `ready` needs ci-ok and skips fork PRs.
  R5 the ready jobs can write labels on a PR: `pull-requests: write` and `issues: write`. (With `issues: write` alone the
     labels API answers 403 on a pull request; seen on this repo's first run, 2026-11-18.)
  R6 addon-release.yml runs on `addon-v*` tag pushes, workflow_call and workflow_dispatch (both with a required string
     input `version`), and only its `resolve` job reads GITHUB_REF_NAME / github.ref_name: a called workflow sees the
     caller's ref (refs/heads/main), so any other job reading it would build or release the wrong name (AD17).
  R7 addon-release.yml has a concurrency group that is never cancelled midway.
  R8 addon-publish.yml exists, runs on push to main and nothing else, calls addon-release.yml with the version, and its
     concurrency group differs from the release workflow's: a called workflow waiting on its caller's group deadlocks.
  R9 ci.yml has the `version` job (an addon PR brings a new CHANGELOG.md version), run when `changes` reports `shipped`;
     ci-ok waits for it (R4).
"""
import json
import pathlib
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"
HOSTED = {"ubuntu-24.04", "windows-2022", "macos-14", "macos-15"}
GATES = {"changes", "ci-ok", "ready"}
PR_WORKFLOWS = {"ci.yml", "ready.yml"}
RELEASE, PUBLISH = "addon-release.yml", "addon-publish.yml"
REF_NAME = ("GITHUB_REF_NAME", "github.ref_name")
FORK_GUARD = "github.event.pull_request.head.repo.full_name == github.repository"


def triggers(doc):
    on = doc.get("on", doc.get(True))  # YAML 1.1 reads a bare `on:` key as True
    if isinstance(on, str):
        return {on}
    return set(on) if on else set()


def runners(job):
    """The runner names a job can get: its runs-on, or every os of the matrix it reads."""
    on = job.get("runs-on")
    names = [on] if isinstance(on, str) else list(on or [])
    out = []
    for n in names:
        if isinstance(n, str) and n.strip().startswith("${{ matrix."):
            key = n.strip()[len("${{ matrix."):].split("}}")[0].strip()
            out += [m[key] for m in (job.get("strategy") or {}).get("matrix", {}).get("include", []) if key in m]
        else:
            out.append(n)
    return out


def on_block(doc):
    on = doc.get("on", doc.get(True))
    return on if isinstance(on, dict) else {}


def version_input_problems(name, on, trigger):
    inp = ((on.get(trigger) or {}).get("inputs") or {}).get("version") or {}
    if inp.get("required") is not True or inp.get("type") != "string":
        return [f"R6 {name}: {trigger} needs a required string input `version`"]
    return []


def release_problems(name, doc):
    """R6 and R7 for addon-release.yml."""
    problems = []
    on = on_block(doc)
    if "addon-v*" not in ((on.get("push") or {}).get("tags") or []):
        problems.append(f"R6 {name}: must still run on `addon-v*` tag pushes")
    for trigger in ("workflow_call", "workflow_dispatch"):
        if trigger not in on:
            problems.append(f"R6 {name}: no {trigger} trigger")
        else:
            problems += version_input_problems(name, on, trigger)
    jobs = doc.get("jobs") or {}
    if "resolve" not in jobs:
        problems.append(f"R6 {name}: no `resolve` job to work out the version once")
    for job_id, job in jobs.items():
        if job_id != "resolve" and any(r in json.dumps(job) for r in REF_NAME):
            problems.append(f"R6 {name} > {job_id}: reads GITHUB_REF_NAME / github.ref_name; use needs.resolve.outputs.version")
    if any(r in json.dumps({str(k): v for k, v in doc.items() if k != "jobs"}) for r in REF_NAME):
        problems.append(f"R6 {name}: reads GITHUB_REF_NAME / github.ref_name outside its jobs")
    c = doc.get("concurrency")
    if not concurrency_group(doc) or not isinstance(c, dict) or c.get("cancel-in-progress") is not False:
        problems.append(f"R7 {name}: needs a concurrency group with cancel-in-progress: false")
    return problems


def concurrency_group(doc):
    c = (doc or {}).get("concurrency")
    return c.get("group") if isinstance(c, dict) else c


def group_prefix(group):
    """A concurrency group's fixed part, before its first expression."""
    return str(group).split("${{")[0]


def publish_problems(name, doc, release_doc):
    """R8 for addon-publish.yml."""
    problems = []
    push = on_block(doc).get("push")
    if triggers(doc) != {"push"} or not isinstance(push, dict) or set(push) != {"branches"} or push["branches"] != ["main"]:
        problems.append(f"R8 {name}: must run on push to main only, found on: {doc.get('on', doc.get(True))!r}")
    calls = [j for j in (doc.get("jobs") or {}).values() if j.get("uses") == f"./.github/workflows/{RELEASE}"]
    if not calls:
        problems.append(f"R8 {name}: no job calls {RELEASE}")
    elif not all("version" in (j.get("with") or {}) for j in calls):
        problems.append(f"R8 {name}: the call to {RELEASE} must pass `version`")
    mine, theirs = concurrency_group(doc), concurrency_group(release_doc)
    if not mine:
        problems.append(f"R8 {name}: needs a concurrency group of its own")
    elif theirs and (mine == theirs or str(mine).startswith(group_prefix(theirs)) or str(theirs).startswith(group_prefix(mine))):
        problems.append(f"R8 {name}: concurrency group {mine!r} can match {RELEASE}'s {theirs!r}; the call would deadlock")
    return problems


def label_permission_problems(name, job):
    perms = job.get("permissions") or {}
    return [f"R5 {name} > ready: `{k}: write` is missing from its permissions" for k in ("pull-requests", "issues") if perms.get(k) != "write"]


def check(workflows_dir=WORKFLOWS):
    problems = []
    docs = {}
    for f in sorted(workflows_dir.glob("*.y*ml")):
        try:
            docs[f.name] = yaml.safe_load(f.read_text()) or {}
        except yaml.YAMLError as e:
            problems.append(f"{f.name}: not valid YAML ({type(e).__name__})")
    for name, doc in docs.items():
        on = triggers(doc)
        if "pull_request_target" in on:
            problems.append(f"R3 {name}: pull_request_target runs with write access on a fork's PR")
        if "pull_request" in on and name not in PR_WORKFLOWS:
            problems.append(f"R3 {name}: runs on pull requests but is neither ci.yml nor ready.yml")
        for job_id, job in (doc.get("jobs") or {}).items():
            if "uses" in job:  # a reusable workflow's own jobs are checked in its own file
                continue
            t = job.get("timeout-minutes")
            cap = 5 if job_id in GATES else 120
            if isinstance(t, str) and t.strip().startswith("${{"):
                pass
            elif not isinstance(t, int) or isinstance(t, bool) or not 1 <= t <= cap:
                problems.append(f"R1 {name} > {job_id}: timeout-minutes is {t!r}, must be a whole number from 1 to {cap}")
            bad = [r for r in runners(job) if r not in HOSTED]
            if bad or not runners(job):
                problems.append(f"R2 {name} > {job_id}: runs on {job.get('runs-on')!r}; only GitHub-hosted runners {sorted(HOSTED)} are allowed here")
    ci = docs.get("ci.yml")
    if ci:
        jobs = ci.get("jobs") or {}
        needs = jobs.get("ci-ok", {}).get("needs") or []
        needs = [needs] if isinstance(needs, str) else needs
        missing = sorted(set(jobs) - set(needs) - {"ci-ok", "ready"})
        if "ci-ok" not in jobs:
            problems.append("R4 ci.yml: no ci-ok job")
        elif missing:
            problems.append(f"R4 ci.yml: ci-ok doesn't wait for {', '.join(missing)}")
        r = jobs.get("ready", {})
        if r.get("needs") != "ci-ok" or FORK_GUARD not in str(r.get("if", "")):
            problems.append("R4 ci.yml: `ready` must need ci-ok and skip fork PRs")
        problems += label_permission_problems("ci.yml", r)
        v = jobs.get("version")
        if not v:
            problems.append("R9 ci.yml: no `version` job (an addon PR must bring a new CHANGELOG.md version)")
        else:
            if "needs.changes.outputs.shipped" not in str(v.get("if", "")):
                problems.append("R9 ci.yml: `version` must run when needs.changes.outputs.shipped is true")
            if "version" not in needs:
                problems.append("R9 ci.yml: ci-ok doesn't wait for `version`")
        if "shipped" not in (jobs.get("changes", {}).get("outputs") or {}):
            problems.append("R9 ci.yml: `changes` has no `shipped` output")
    ry = docs.get("ready.yml")
    if ry and FORK_GUARD not in str(ry.get("jobs", {}).get("ready", {}).get("if", "")):
        problems.append("R4 ready.yml: its job must skip fork PRs")
    if ry:
        problems += label_permission_problems("ready.yml", ry.get("jobs", {}).get("ready", {}))
    if RELEASE in docs:
        problems += release_problems(RELEASE, docs[RELEASE])
    else:
        problems.append(f"R6 {RELEASE}: missing")
    if PUBLISH in docs:
        problems += publish_problems(PUBLISH, docs[PUBLISH], docs.get(RELEASE))
    else:
        problems.append(f"R8 {PUBLISH}: missing (merging to main publishes the addon)")
    return problems


if __name__ == "__main__":
    found = check()
    for p in found:
        print(p)
    print(f"workflows check: {len(list(WORKFLOWS.glob('*.y*ml')))} workflow files, {len(found)} problem(s)")
    sys.exit(1 if found else 0)
