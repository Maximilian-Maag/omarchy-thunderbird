"""Unit tests for the guard extension's manifest and bin/omarchy-thunderbird-xpi.

The extension's security logic lives in guard-engine.js (tested by the js kind). This
covers the packaging around it: the manifest Thunderbird must accept, and the xpi the
build tool produces and installs.
"""

import importlib.machinery
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

REPO = pathlib.Path(__file__).resolve().parent.parent
EXT = REPO / "extension"
XPI_PATH = REPO / "bin/omarchy-thunderbird-xpi"
GECKO_ID = "guard@omarchy-thunderbird.maximilian-maag"


def load_module(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    try:
        loader.exec_module(module)
    except SystemExit as exc:
        raise ImportError("%s exited at import (%r)" % (name, exc)) from exc
    return module


xpi = load_module("tb_xpi", XPI_PATH)


class ManifestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads((EXT / xpi.MANIFEST_TEMPLATE).read_text())

    def test_required_keys_present(self):
        for key in ("manifest_version", "name", "version", "background"):
            self.assertIn(key, self.manifest)

    def test_gecko_id_matches_the_install_filename(self):
        self.assertEqual(xpi.extension_id(self.manifest), GECKO_ID)

    def test_background_loads_engines_then_background(self):
        scripts = self.manifest["background"]["scripts"]
        self.assertEqual(scripts, ["guard-rules.js", "guard-engine.js", "sort-engine.js", "background.js"])
        for name in scripts:
            self.assertTrue((EXT / name).is_file(), "missing %s" % name)

    # Each WebExtension API the background calls, mapped to the permission it
    # requires (Thunderbird's schemas: messages.update needs messagesUpdate and
    # messages.move needs messagesMove — NOT the coarse messagesModify, which only
    # gates script injection). Deriving the required set from the source means a new
    # call cannot slip in without its permission, which is exactly how the missing
    # messagesUpdate/messagesMove went unnoticed until it was checked by hand.
    API_PERMISSIONS = {
        "browser.messages.update(": "messagesUpdate",
        "browser.messages.move(": "messagesMove",
        "browser.messages.get(": "messagesRead",
        "browser.messages.getFull(": "messagesRead",
        "browser.accounts.list(": "accountsRead",
        "browser.messageDisplayScripts.register(": "messagesModify",
        "browser.notifications.create(": "notifications",
    }

    def test_requests_every_permission_the_background_needs(self):
        source = (EXT / "background.js").read_text()
        for call, perm in self.API_PERMISSIONS.items():
            if call in source:
                self.assertIn(perm, self.manifest["permissions"],
                              "%s needs the %s permission" % (call, perm))

    def test_requests_the_base_permissions_it_uses(self):
        for perm in ("messagesRead", "messagesModify", "notifications"):
            self.assertIn(perm, self.manifest["permissions"])


class BuildCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.out = pathlib.Path(self._tmp.name) / "guard.xpi"

    def tearDown(self):
        self._tmp.cleanup()

    def test_xpi_contains_the_extension_files(self):
        xpi.build_xpi(EXT, self.out)
        with zipfile.ZipFile(self.out) as archive:
            names = archive.namelist()
        self.assertIn("manifest.json", names)
        self.assertIn("guard-engine.js", names)
        self.assertIn("guard-rules.js", names)
        self.assertIn("sort-engine.js", names)
        self.assertIn("background.js", names)

    def test_xpi_bundles_the_rule_config(self):
        xpi.build_xpi(EXT, self.out)
        with zipfile.ZipFile(self.out) as archive:
            rules = json.loads(archive.read("config/rules.json"))
            tags = json.loads(archive.read("config/tags.json"))
        self.assertTrue(rules["rules"])
        self.assertTrue(tags["tags"])

    def test_background_moves_through_the_verified_api(self):
        # messages.move(ids, destination) exists (schemas/messages.json, name "move"),
        # and the destination is resolved by the engine rather than guessed.
        source = (EXT / "background.js").read_text()
        self.assertIn("browser.messages.move([message.id], destination)", source)
        self.assertIn("SortEngine.chooseFolder(", source)
        self.assertIn("browser.accounts.list()", source)

    def test_background_registers_the_banner_scripts(self):
        # messageDisplayScripts.register({js, css}) — namespace confirmed in
        # chrome/messenger/content/messenger/schemas/extensionScripts.json.
        source = (EXT / "background.js").read_text()
        self.assertIn("browser.messageDisplayScripts.register({", source)
        for name in ("guard-banner-model.js", "guard-banner.js", "guard-banner.css"):
            self.assertIn(name, source, "banner asset %s is not registered" % name)
            self.assertTrue((EXT / name).is_file(), "missing banner asset %s" % name)

    def test_xpi_bundles_the_banner_assets(self):
        xpi.build_xpi(EXT, self.out)
        with zipfile.ZipFile(self.out) as archive:
            names = archive.namelist()
        for name in ("guard-banner-model.js", "guard-banner.js", "guard-banner.css"):
            self.assertIn(name, names)

    def test_the_manifest_is_renamed_to_manifest_json_inside_the_archive(self):
        # Thunderbird looks for `manifest.json` at the archive root, and the repository
        # must not contain a second file by that name: the marketplace reads any
        # `manifest.json` in the tree as a plugin manifest and refuses a repo with two.
        xpi.build_xpi(EXT, self.out)
        with zipfile.ZipFile(self.out) as archive:
            names = archive.namelist()
        self.assertIn(xpi.MANIFEST_IN_ARCHIVE, names)
        self.assertNotIn(xpi.MANIFEST_TEMPLATE, names)

    def test_manifest_in_the_xpi_parses_and_has_the_id(self):
        xpi.build_xpi(EXT, self.out)
        with zipfile.ZipFile(self.out) as archive:
            manifest = json.loads(archive.read("manifest.json"))
        self.assertEqual(xpi.extension_id(manifest), GECKO_ID)

    def test_build_is_byte_identical_across_runs(self):
        first = pathlib.Path(self._tmp.name) / "a.xpi"
        second = pathlib.Path(self._tmp.name) / "b.xpi"
        xpi.build_xpi(EXT, first)
        xpi.build_xpi(EXT, second)
        self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_entries_use_the_fixed_timestamp(self):
        # The archive is reproducible only because every entry carries the fixed zip
        # epoch timestamp, not the build time.
        xpi.build_xpi(EXT, self.out)
        with zipfile.ZipFile(self.out) as archive:
            for info in archive.infolist():
                self.assertEqual(info.date_time, (1980, 1, 1, 0, 0, 0), info.filename)

    def test_files_to_pack_excludes_directories(self):
        (EXT / "subdir").exists()
        names = [p.name for p in xpi.files_to_pack(EXT)]
        self.assertIn(xpi.MANIFEST_TEMPLATE, names)
        self.assertTrue(all(p.is_file() for p in xpi.files_to_pack(EXT)))

    def test_build_creates_missing_parent_directories(self):
        nested = pathlib.Path(self._tmp.name) / "deep" / "nested" / "guard.xpi"
        xpi.build_xpi(EXT, nested)
        self.assertTrue(nested.is_file())

    def test_missing_bundled_config_is_rejected(self):
        # Without config/rules.json the extension loads but sorts nothing; the build must
        # fail loudly rather than ship an xpi that silently does not work.
        missing = (pathlib.Path(self._tmp.name) / "nope" / "rules.json", "config/rules.json")
        with mock.patch.object(xpi, "EXTRA_FILES", [missing]):
            with self.assertRaises(ValueError):
                xpi.build_xpi(EXT, self.out)

    def test_missing_manifest_key_is_rejected(self):
        broken = pathlib.Path(self._tmp.name) / "ext"
        broken.mkdir()
        (broken / xpi.MANIFEST_TEMPLATE).write_text('{"name": "x"}')
        with self.assertRaises(ValueError):
            xpi.build_xpi(broken, self.out)


class InstallCase(unittest.TestCase):
    def test_install_copies_xpi_into_the_profile_extensions_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            profile = root / "thunderbird" / "abc.default-release"
            profile.mkdir(parents=True)
            (root / "thunderbird" / "profiles.ini").write_text(
                "[Profile0]\nName=default\nPath=abc.default-release\nDefault=1\nIsRelative=1\n")
            out = root / "guard.xpi"
            env = dict(os.environ, XDG_CONFIG_HOME=str(root))
            # The profile discovery is what this case covers; the signature gate is held by
            # SignedInstallCase, so the unsigned build is requested explicitly here.
            result = subprocess.run(
                [sys.executable, str(XPI_PATH), "--install", "--allow-unsigned", "--out", str(out)],
                env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            dest = profile / "extensions" / ("%s.xpi" % GECKO_ID)
            self.assertTrue(dest.is_file(), "xpi not installed into the profile")
            with zipfile.ZipFile(dest) as archive:
                self.assertIn("manifest.json", archive.namelist())


class ResolveProfileCase(unittest.TestCase):
    def fake_run(self, returncode, stdout):
        return mock.patch.object(xpi.subprocess, "run",
                                 lambda cmd, **kw: mock.Mock(returncode=returncode, stdout=stdout))

    def test_explicit_path_bypasses_the_finder(self):
        with mock.patch.object(xpi.subprocess, "run") as run:
            self.assertEqual(xpi.resolve_profile("/tmp/p"), pathlib.Path("/tmp/p"))
            run.assert_not_called()

    def test_finder_result_is_parsed(self):
        with self.fake_run(0, "/var/tmp/tb/abc\n"):
            self.assertEqual(xpi.resolve_profile(None), pathlib.Path("/var/tmp/tb/abc"))

    def test_nonzero_returncode_yields_none(self):
        with self.fake_run(1, "/var/tmp/tb/abc\n"):
            self.assertIsNone(xpi.resolve_profile(None))

    def test_empty_stdout_yields_none(self):
        with self.fake_run(0, "  \n"):
            self.assertIsNone(xpi.resolve_profile(None))


class SignedInstallCase(unittest.TestCase):
    """The install path loads a signed xpi, or nothing at all.

    `xpinstall.signatures.required=false` used to be written into the profile so an unsigned
    build would load, which weakens add-on checking for the whole profile — the marketplace
    review of the listing asked for the supported signed path instead. These tests hold the
    install path to that: a signed archive is checked for the signature entries, an unsigned
    archive is refused unless the operator asks for it explicitly, and nothing here writes a
    preference.
    """

    def setUp(self):
        self.work = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.work, ignore_errors=True))
        self.profile = self.work / "profile"
        (self.profile / "extensions").mkdir(parents=True)

    def archive(self, name, signed):
        path = self.work / name
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("manifest.json", json.dumps(xpi.load_manifest(EXT)))
            if signed:
                archive.writestr("META-INF/mozilla.rsa", b"\x00signature")
                archive.writestr("META-INF/mozilla.sf", b"Signature-Version: 1.0\n")
        return path

    def run_install(self, *argv):
        return xpi.main(["--install", "--profile", str(self.profile), *argv])

    def installed(self):
        return (self.profile / "extensions" / ("%s.xpi" % GECKO_ID)).exists()

    def test_a_signed_archive_is_recognised(self):
        self.assertTrue(xpi.is_signed(self.archive("signed.xpi", signed=True)))

    def test_an_unsigned_archive_is_not(self):
        self.assertFalse(xpi.is_signed(self.archive("plain.xpi", signed=False)))

    def test_a_file_that_is_not_an_archive_is_not_signed(self):
        broken = self.work / "broken.xpi"
        broken.write_bytes(b"not a zip")
        self.assertFalse(xpi.is_signed(broken))

    def test_a_signed_archive_is_installed_byte_for_byte(self):
        signed = self.archive("signed.xpi", signed=True)
        self.assertEqual(self.run_install("--signed-xpi", str(signed)), 0)
        dest = self.profile / "extensions" / ("%s.xpi" % GECKO_ID)
        self.assertEqual(dest.read_bytes(), signed.read_bytes())

    def test_an_archive_without_a_signature_is_refused(self):
        unsigned = self.archive("plain.xpi", signed=False)
        self.assertNotEqual(self.run_install("--signed-xpi", str(unsigned)), 0)
        self.assertFalse(self.installed())

    def test_a_missing_signed_archive_is_refused(self):
        self.assertNotEqual(self.run_install("--signed-xpi", str(self.work / "nope.xpi")), 0)
        self.assertFalse(self.installed())

    def test_plain_install_is_refused(self):
        """`--install` alone used to build and sideload; it must ask for a signature now."""
        self.assertNotEqual(self.run_install("--out", str(self.work / "guard.xpi")), 0)
        self.assertFalse(self.installed())

    def test_allow_unsigned_installs_but_writes_no_preference(self):
        self.assertEqual(self.run_install("--allow-unsigned", "--out", str(self.work / "g.xpi")), 0)
        self.assertTrue(self.installed())
        prefs = self.profile / "user.js"
        self.assertFalse(prefs.exists() and "xpinstall" in prefs.read_text())


if __name__ == "__main__":
    unittest.main()
