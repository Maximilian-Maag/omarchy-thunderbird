#!/usr/bin/env python3
"""Merge or withdraw this plugin's managed policies in a distribution policies.json.

Thunderbird reads exactly one ``policies.json`` from its distribution directory, so a
plugin that needs a managed preference cannot write a file of its own — and must not
replace a file an administrator already owns. This tool does the two operations that are
needed instead, on stdin and stdout so no temporary file exists for a same-user process to
rewrite between the read and root's write:

    merge_policies.py --ours bin/policies.json            < current  > merged
    merge_policies.py --remove --ours bin/policies.json   < current  > withdrawn

Only the keys under ``policies`` are considered. A key the administrator has set to a
different value is kept as it is, and the difference is reported on stderr: the plugin
never overrides an administrator's choice. ``--remove`` takes back exactly the keys whose
value is still the one this plugin wrote, so an entry edited afterwards survives.

Exit status is 0 for both a changed and an unchanged result; the caller compares the text
it printed to decide whether anything has to be written.
"""

import argparse
import json
import sys

INDENT = 2


def load_current(text: str, path: str) -> dict:
    """The policies.json this run merges into, or an error for anything but an empty file."""
    if not text.strip():
        return {}
    try:
        document = json.loads(text)
    except ValueError as exc:
        raise ValueError("%s is not JSON: %s" % (path, exc)) from exc
    if not isinstance(document, dict):
        raise ValueError("%s is not a JSON object" % path)
    return document


def merge(existing, ours, path, conflicts):
    """`existing` with our entries added where nothing of the administrator's is in the way."""
    if not isinstance(existing, dict) or not isinstance(ours, dict):
        # A scalar on either side: the administrator's value is the one that stays.
        if existing != ours:
            conflicts.append(path)
        return existing
    merged = dict(existing)
    for key, value in ours.items():
        where = "%s.%s" % (path, key) if path else key
        if key not in merged:
            merged[key] = value
        elif isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key] = merge(merged[key], value, where, conflicts)
        elif merged[key] != value:
            conflicts.append(where)
    return merged


def withdraw(existing, ours, path):
    """`existing` without the entries whose value is still exactly the one we wrote."""
    if not isinstance(existing, dict) or not isinstance(ours, dict):
        return existing
    kept = {}
    for key, value in existing.items():
        where = "%s.%s" % (path, key) if path else key
        if key in ours:
            if value == ours[key]:
                continue
            if isinstance(value, dict) and isinstance(ours[key], dict):
                remaining = withdraw(value, ours[key], where)
                if remaining:
                    kept[key] = remaining
                continue
        kept[key] = value
    return kept


def render(document: dict) -> str:
    return json.dumps(document, indent=INDENT, sort_keys=True) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--ours", required=True, help="the policies this plugin owns")
    parser.add_argument("--remove", action="store_true", help="take our entries back out")
    parser.add_argument("--path", default="policies.json", help="the name to report in errors")
    args = parser.parse_args(argv)

    with open(args.ours, encoding="utf-8") as handle:
        ours = json.load(handle).get("policies", {})
    try:
        current = load_current(sys.stdin.read(), args.path)
    except ValueError as exc:
        print("omarchy-thunderbird: %s" % exc, file=sys.stderr)
        return 2

    theirs = current.get("policies", {})
    if not isinstance(theirs, dict):
        print("omarchy-thunderbird: %s has no policies object" % args.path, file=sys.stderr)
        return 2

    if args.remove:
        remaining = withdraw(theirs, ours, "")
        result = dict(current)
        if remaining:
            result["policies"] = remaining
        else:
            result.pop("policies", None)
        sys.stdout.write(render(result))
        return 0

    conflicts = []
    merged = merge(theirs, ours, "", conflicts)
    for where in conflicts:
        print(
            "omarchy-thunderbird: %s.policies.%s is set here and differs from ours — kept as it is"
            % (args.path, where),
            file=sys.stderr,
        )
    if merged == theirs and "policies" in current:
        sys.stdout.write(render(current))
        return 0
    result = dict(current)
    result["policies"] = merged
    sys.stdout.write(render(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
