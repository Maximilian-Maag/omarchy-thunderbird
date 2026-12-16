#!/usr/bin/env python3
"""Merge or withdraw this plugin's managed policies in a distribution policies.json.

Thunderbird reads exactly one ``policies.json`` from its distribution directory, so a
plugin that needs a managed preference cannot write a file of its own — and must not
replace a file an administrator already owns. This tool does the two operations that are
needed instead, on stdin and stdout so no temporary file exists for a same-user process to
rewrite between the read and root's write:

    merge_policies.py --ours bin/policies.json            < current  > merged
    merge_policies.py --remove --ours bin/policies.json \
        --owned-json '["DisableTelemetry"]'              < current  > withdrawn

Ownership is recorded, not inferred. A merge reports the entries it *inserted*
(``--json`` adds them to the output) and the installer keeps that list beside the file;
a withdrawal removes only those entries, and only while their value is still the one this
plugin wrote. An entry an administrator already had — even with the same value — was never
inserted by us and is never removed.

Only the keys under ``policies`` are considered. A key the administrator has set to a
different value is kept as it is, and the difference is reported on stderr: the plugin
never overrides an administrator's choice.

Exit status is 0 for both a changed and an unchanged result; the caller compares the text
it printed to decide whether anything has to be written. Exit status 2 means the file was
not readable as the document it claims to be.
"""

import argparse
import json
import sys

INDENT = 2
# How a path below ``policies`` is written down. A dot would not do: the nested keys in a
# `Preferences` block are preference names, which contain dots themselves. The unit separator
# cannot occur in a policy name or a preference, and JSON escapes it, so the recorded list
# stays readable.
PATH_SEPARATOR = "\x1f"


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


def merge(existing, ours, path, conflicts, added):
    """`existing` with our entries added where nothing of the administrator's is in the way.

    Every entry this call *inserts* is recorded in `added` as a dotted path; entries that were
    already there are not, however equal they are to ours — that difference is what keeps the
    withdrawal from removing something the administrator set up.
    """
    if not isinstance(existing, dict) or not isinstance(ours, dict):
        # A scalar on either side: the administrator's value is the one that stays.
        if existing != ours:
            conflicts.append(path)
        return existing
    merged = dict(existing)
    for key, value in ours.items():
        where = "%s%s%s" % (path, PATH_SEPARATOR, key) if path else key
        if key not in merged:
            merged[key] = value
            added.append(where)
        elif isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key] = merge(merged[key], value, where, conflicts, added)
        elif merged[key] != value:
            conflicts.append(where)
    return merged


def resolve(document, path):
    """The value at a dotted path, or raise KeyError."""
    node = document
    for part in path.split(PATH_SEPARATOR):
        if not isinstance(node, dict) or part not in node:
            raise KeyError(path)
        node = node[part]
    return node


def record(document, path):
    """The container a dotted path lives in, or raise KeyError.

    A container somebody replaced with a list or a string is not a container: the entry below it
    is gone as far as this tool is concerned, and saying KeyError keeps a malformed file from
    turning into an AttributeError halfway through a withdrawal.
    """
    parts = path.split(PATH_SEPARATOR)
    node = document
    for part in parts[:-1]:
        if not isinstance(node, dict) or part not in node:
            raise KeyError(path)
        node = node[part]
    if not isinstance(node, dict):
        raise KeyError(path)
    return node, parts[-1]


def withdraw(existing, ours, owned):
    """`existing` without the entries we recorded as ours, while they still hold our value.

    `owned` is the list the install reported: a dotted path per entry it inserted. A path whose
    value has been changed since is left alone — that is somebody's decision now — and a path
    that is not in the list is never touched, even when its value happens to equal ours.
    """
    result = json.loads(json.dumps(existing))
    for path in owned:
        try:
            container, key = record(result, path)
            ours_value = resolve(ours, path)
        except KeyError:
            # We did not put anything there, or it is already gone.
            continue
        if container.get(key) != ours_value:
            continue
        del container[key]
        # A container that existed only to hold our entry goes with it.
        prune(result, path)
    return result


def prune(document, path):
    """Drop the containers a removed entry leaves empty, up to the policies root."""
    parts = path.split(PATH_SEPARATOR)
    for depth in range(len(parts) - 1, 0, -1):
        prefix = PATH_SEPARATOR.join(parts[:depth])
        try:
            container, key = record(document, prefix)
        except KeyError:
            return
        if container.get(key) == {}:
            del container[key]
        else:
            return


def render(document: dict) -> str:
    return json.dumps(document, indent=INDENT, sort_keys=True) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--ours", required=True, help="the policies this plugin owns")
    parser.add_argument("--remove", action="store_true", help="take our entries back out")
    parser.add_argument(
        "--owned-json",
        default=None,
        help="with --remove: the entries a previous install inserted (a JSON list of paths)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="print the merge as an object with the document and the entries it inserted",
    )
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
        try:
            owned = json.loads(args.owned_json) if args.owned_json else []
        except ValueError as exc:
            print("omarchy-thunderbird: the recorded ownership list is not JSON: %s" % exc,
                  file=sys.stderr)
            return 2
        if not isinstance(owned, list):
            print("omarchy-thunderbird: the recorded ownership list is not a list", file=sys.stderr)
            return 2
        result = dict(current)
        remaining = withdraw(theirs, ours, owned)
        if remaining:
            result["policies"] = remaining
        else:
            result.pop("policies", None)
        sys.stdout.write(render(result))
        return 0

    conflicts = []
    added = []
    merged = merge(theirs, ours, "", conflicts, added)
    for where in conflicts:
        print(
            "omarchy-thunderbird: %s.policies.%s is set here and differs from ours — kept as it is"
            % (args.path, where),
            file=sys.stderr,
        )
    result = dict(current)
    result["policies"] = merged
    if args.json:
        sys.stdout.write(json.dumps({"file": result, "added": added}, indent=INDENT,
                                    sort_keys=True) + "\n")
        return 0
    if merged == theirs and "policies" in current:
        sys.stdout.write(render(current))
        return 0
    sys.stdout.write(render(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
