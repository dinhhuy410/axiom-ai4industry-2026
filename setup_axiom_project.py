#!/usr/bin/env python3
"""Read-only audit of AXIOM's existing GitHub Project; legacy bootstrap retired.

No creation, mutation, assignment or status/deadline updates. Historical P0/P1
estimates are not current capacity. Run --audit explicitly with authenticated gh.
"""
import argparse
import json
import shutil
import subprocess
import sys

OWNER = "dinhhuy410"
REPO = OWNER + "/axiom-ai4industry-2026"
TITLE = "Team AXIOM — AI4Industry 2026"
ISSUE_NUMBERS = range(2, 17)  # historical IDs; not a new assignment
CHECKPOINT = "2026-12-16"
CONTEST = "2026-12-18"
AWARDS = "2026-12-19"


def gh_read(*args, json_output=True):
    allowed = {("api", "user"), ("issue", "view"),
               ("project", "list"), ("project", "item-list")}
    if tuple(args[:2]) not in allowed:
        raise ValueError("Read-only audit command not allowed")
    result = subprocess.run(
        ["gh", *map(str, args)], capture_output=True,
        encoding="utf-8", check=True, timeout=60,
    )
    return json.loads(result.stdout) if json_output else result.stdout.strip()


def audit():
    if not shutil.which("gh"):
        raise RuntimeError("GitHub CLI not installed")
    login = gh_read("api", "user", "--jq", ".login", json_output=False)
    if login.casefold() != OWNER.casefold():
        raise RuntimeError("Wrong authenticated account; no changes made")
    issues = []
    for number in ISSUE_NUMBERS:
        issues.append(gh_read(
            "issue", "view", number, "-R", REPO, "--json",
            "number,title,state,assignees,labels,url,updatedAt",
        ))
    projects = gh_read("project", "list", "--owner", OWNER,
                       "--limit", "1000", "--format", "json")
    matches = [x for x in projects["projects"] if x.get("title") == TITLE]
    if len(matches) != 1:
        raise RuntimeError("Expected exactly one existing Project; inspect manually")
    project = matches[0]
    items = gh_read("project", "item-list", project["number"],
                    "--owner", OWNER, "--limit", "1000", "--format", "json")
    return {
        "mode": "READ_ONLY", "checkpoint": CHECKPOINT, "contest": CONTEST,
        "awards": AWARDS, "issues": issues, "project": project, "items": items,
        "notes": ["Issues #2–16 are historical scope, not full repo inventory.",
                  "Project list/item limits are 1000; inspect pagination if reached.",
                  "Raw board fields may contain obsolete deadlines/effort.",
                  "Capacity, actual effort, review and test evidence require separate verification."],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", action="store_true", help="Read current GitHub metadata")
    args = parser.parse_args(argv)
    if not args.audit:
        print("Legacy bootstrap retired. No network or writes. Use --audit for read-only inventory.")
        return 0
    print(json.dumps(audit(), ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (RuntimeError, ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
        print(f"STOP: {exc}", file=sys.stderr)
        sys.exit(1)
