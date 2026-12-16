"""Unit tests for tools/merge_policies.py.

Thunderbird reads one `policies.json` from its distribution directory, so the plugin's managed
preferences are merged into whatever is already there instead of overwriting it. These tests pin
the two operations a distribution file has to survive: a merge that never overrides an
administrator's value, and a withdrawal that takes back only what is still ours.
"""

import importlib.machinery
import importlib.util
import io
import json
import pathlib
import unittest
from contextlib import redirect_stderr, redirect_stdout

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL_PATH = REPO / "tools/merge_policies.py"


def load_module(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


tool = load_module("merge_policies", TOOL_PATH)


def run(ours, current, remove=False, as_json=False):
    """The tool as a person runs it: ours on a path, the current file on stdin."""
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "ours.json"
        path.write_text(json.dumps({"policies": ours}))
        argv = ["--ours", str(path)]
        if remove:
            argv.insert(0, "--remove")
        if as_json:
            argv.insert(0, "--json")
        out, err = io.StringIO(), io.StringIO()
        stdin = io.StringIO(json.dumps(current) if current is not None else "")
        import sys

        saved = sys.stdin
        sys.stdin = stdin
        try:
            with redirect_stdout(out), redirect_stderr(err):
                code = tool.main(argv)
        finally:
            sys.stdin = saved
        return code, out.getvalue(), err.getvalue()


OURS = {"DisableTelemetry": True, "Preferences": {"mail.a": {"Value": 1, "Status": "default"}}}
# The ownership cases use the policies the plugin actually ships, because the point is what the
# installer records about *its own* entries.
SHIPPED = json.loads((REPO / "bin/policies.json").read_text())["policies"]


class MergeCase(unittest.TestCase):
    def test_an_empty_file_becomes_ours(self):
        code, out, _ = run(OURS, None)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {"policies": OURS})

    def test_an_administrators_key_survives(self):
        theirs = {"policies": {"Cookies": {"Allow": ["https://example.org"]}}}
        code, out, _ = run(OURS, theirs)
        self.assertEqual(code, 0)
        merged = json.loads(out)["policies"]
        self.assertEqual(merged["Cookies"], {"Allow": ["https://example.org"]})
        self.assertTrue(merged["DisableTelemetry"])

    def test_a_conflicting_value_is_theirs_and_is_reported(self):
        theirs = {"policies": {"DisableTelemetry": False}}
        code, out, err = run(OURS, theirs)
        self.assertEqual(code, 0)
        self.assertFalse(json.loads(out)["policies"]["DisableTelemetry"])
        self.assertIn("differs from ours", err)

    def test_identical_entries_are_not_a_conflict(self):
        code, _, err = run(OURS, {"policies": OURS})
        self.assertEqual(code, 0)
        self.assertEqual(err, "")

    def test_a_nested_dict_is_merged_not_replaced(self):
        theirs = {"policies": {"Preferences": {"mail.b": {"Value": 2}}}}
        merged = json.loads(run(OURS, theirs)[1])["policies"]["Preferences"]
        self.assertIn("mail.a", merged)
        self.assertIn("mail.b", merged)

    def test_other_top_level_keys_are_untouched(self):
        theirs = {"policies": {}, "something_else": {"kept": True}}
        out = json.loads(run(OURS, theirs)[1])
        self.assertEqual(out["something_else"], {"kept": True})

    def test_a_file_that_is_not_json_is_refused(self):
        import sys
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "ours.json"
            path.write_text(json.dumps({"policies": OURS}))
            out, err = io.StringIO(), io.StringIO()
            saved = sys.stdin
            sys.stdin = io.StringIO("not json at all")
            try:
                with redirect_stdout(out), redirect_stderr(err):
                    code = tool.main(["--ours", str(path)])
            finally:
                sys.stdin = saved
        self.assertEqual(code, 2)
        self.assertIn("not JSON", err.getvalue())
        self.assertEqual(out.getvalue(), "")


class RenderCase(unittest.TestCase):
    """The text this tool prints is what root writes, so its shape is asserted, not implied."""

    def test_the_output_is_two_space_indented_sorted_and_newline_terminated(self):
        text = tool.render({"policies": {"b": 1, "a": {"nested": True}}})
        self.assertEqual(
            text,
            '{\n  "policies": {\n    "a": {\n      "nested": true\n    },\n    "b": 1\n  }\n}\n',
        )

    def test_the_help_text_names_what_the_tool_does(self):
        buf = io.StringIO()
        with redirect_stdout(buf), self.assertRaises(SystemExit):
            tool.main(["--help"])
        # argparse wraps the description, so a fragment of the first line is what to look for.
        self.assertIn("Merge or withdraw this plugin's managed policies", buf.getvalue())

    def test_ours_is_required(self):
        with self.assertRaises(SystemExit):
            tool.main([])


class OwnershipCase(unittest.TestCase):
    """What a withdrawal may remove is recorded at install time, never inferred from a value.

    The reviewer's case: an administrator who already set `DisableTelemetry: true` before the
    plugin was installed. The value matches ours, so a value-equality rule would delete their
    entry on uninstall. The merge therefore reports which entries it *inserted*, the installer
    keeps that list beside the file, and the withdrawal is limited to it.
    """

    def merge_with_ownership(self, current):
        code, out, _ = run(SHIPPED, current, as_json=True)
        self.assertEqual(code, 0)
        return json.loads(out)

    def test_an_entry_the_administrator_already_had_is_not_recorded_as_ours(self):
        merged = self.merge_with_ownership({"policies": {"DisableTelemetry": True}})
        self.assertNotIn("DisableTelemetry", merged["added"])
        self.assertIn("DisableAppUpdate", merged["added"])

    def test_a_nested_preference_is_recorded_by_its_full_key(self):
        merged = self.merge_with_ownership({"policies": {"Preferences": {"other.pref": {"Value": 1}}}})
        self.assertIn("Preferences\x1fmail.shell.checkDefaultClient", merged["added"])

    def test_an_administrators_matching_entry_survives_the_withdrawal(self):
        current = {"policies": {"DisableTelemetry": True}}
        merged = self.merge_with_ownership(current)
        remaining = withdraw_with(merged["file"], merged["added"])
        self.assertEqual(remaining["policies"].get("DisableTelemetry"), True)

    def test_an_entry_we_inserted_is_withdrawn(self):
        merged = self.merge_with_ownership({"policies": {}})
        remaining = withdraw_with(merged["file"], merged["added"])
        self.assertEqual(remaining, {})

    def test_an_entry_we_inserted_and_someone_changed_stays(self):
        merged = self.merge_with_ownership({"policies": {}})
        edited = json.loads(json.dumps(merged["file"]))
        edited["policies"]["DisableTelemetry"] = False
        remaining = withdraw_with(edited, merged["added"])
        self.assertEqual(remaining["policies"], {"DisableTelemetry": False})

    def test_a_nested_entry_we_inserted_goes_and_theirs_stays(self):
        merged = self.merge_with_ownership({"policies": {"Preferences": {"other.pref": {"Value": 1}}}})
        remaining = withdraw_with(merged["file"], merged["added"])
        self.assertEqual(remaining["policies"], {"Preferences": {"other.pref": {"Value": 1}}})



    def test_a_container_replaced_with_a_list_is_survived(self):
        """The recorded path may point below something that is no longer an object."""
        current = {"policies": {"Preferences": []}}
        owned = ["Preferences\x1fmail.shell.checkDefaultClient"]
        self.assertEqual(withdraw_with(current, owned), current)

    def test_resolve_refuses_a_path_below_a_scalar(self):
        # A string is the interesting case: `"b" in "abc"` is true, so only the type check stops
        # the walk, and without it the walk would raise TypeError instead of KeyError.
        with self.assertRaises(KeyError):
            tool.resolve({"a": "abc"}, "a\x1fb")
        with self.assertRaises(KeyError):
            tool.resolve({"a": [1]}, "a\x1fb")

    def test_record_refuses_a_non_object_container(self):
        with self.assertRaises(KeyError):
            tool.record({"a": [1]}, "a\x1fb")

    def test_an_empty_record_withdraws_nothing(self):
        current = {"policies": dict(OURS)}
        self.assertEqual(withdraw_with(current, []), current)


def withdraw_with(document, owned):
    """The tool's withdrawal, as the uninstaller runs it: owned list on the command line."""
    import sys

    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "ours.json"
        path.write_text(json.dumps({"policies": SHIPPED}))
        out = io.StringIO()
        saved = sys.stdin
        sys.stdin = io.StringIO(json.dumps(document))
        try:
            with redirect_stdout(out):
                code = tool.main([
                    "--remove", "--ours", str(path), "--owned-json", json.dumps(owned),
                ])
        finally:
            sys.stdin = saved
    assert code == 0
    return json.loads(out.getvalue())


if __name__ == "__main__":
    unittest.main()
