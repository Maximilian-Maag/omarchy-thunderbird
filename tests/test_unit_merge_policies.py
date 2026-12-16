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


def run(ours, current, remove=False):
    """The tool as a person runs it: ours on a path, the current file on stdin."""
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "ours.json"
        path.write_text(json.dumps({"policies": ours}))
        argv = ["--ours", str(path)]
        if remove:
            argv.insert(0, "--remove")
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


class WithdrawCase(unittest.TestCase):
    def test_our_entries_are_taken_back_out(self):
        code, out, _ = run(OURS, {"policies": OURS}, remove=True)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {})

    def test_an_administrators_entry_beside_ours_stays(self):
        current = {"policies": dict(OURS, Cookies={"Allow": ["https://x.test"]})}
        remaining = json.loads(run(OURS, current, remove=True)[1])["policies"]
        self.assertEqual(remaining, {"Cookies": {"Allow": ["https://x.test"]}})

    def test_an_entry_someone_edited_afterwards_stays(self):
        current = {"policies": dict(OURS, DisableTelemetry=False)}
        remaining = json.loads(run(OURS, current, remove=True)[1])["policies"]
        self.assertEqual(remaining, {"DisableTelemetry": False})

    def test_a_nested_entry_edited_afterwards_stays(self):
        current = {"policies": {"Preferences": {"mail.a": {"Value": 9}}}}
        remaining = json.loads(run(OURS, current, remove=True)[1])["policies"]
        self.assertEqual(remaining, {"Preferences": {"mail.a": {"Value": 9}}})

    def test_nothing_of_ours_leaves_the_file_alone(self):
        current = {"policies": {"Cookies": {"Allow": ["https://x.test"]}}}
        out = json.loads(run(OURS, current, remove=True)[1])
        self.assertEqual(out, current)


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


if __name__ == "__main__":
    unittest.main()
