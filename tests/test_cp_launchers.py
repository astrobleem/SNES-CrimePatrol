"""Run the inventory entry point and smoke-test the Windows wrappers."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Launchers(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name)
        self.media = self.base / "My Movies & Tests!"
        self.media.mkdir()

    def test_inventory_works_without_site_packages(self):
        (self.media / "example.mpg").touch()
        listing = self.base / "CrimePatrol-files.json"
        subprocess.run([sys.executable, "-S", str(ROOT / "tools" / "cp_media.py"),
                        "inventory", str(self.media), "--output", str(listing)],
                       cwd=self.base, check=True)
        self.assertEqual(json.loads(listing.read_text())[0]["path"], "example.mpg")

    @unittest.skipUnless(os.name == "nt", "requires Windows cmd.exe")
    def test_windows_default_paths_and_dropped_folder(self):
        kit = self.base / "Kit with spaces"
        for directory in ("prebuilt", "distribution", "tools", "data/crimepack/Crime Patrol"):
            (kit / directory).mkdir(parents=True)
        for launcher in ("ListMovies.cmd", "BuildMovies.cmd", "TryStore.cmd"):
            shutil.copyfile(ROOT / launcher, kit / launcher)
        for script in ("cp_media.py", "build_campaign.py"):
            (kit / "tools" / script).write_text(
                'import json, pathlib, sys\n'
                'pathlib.Path("args.json").write_text(json.dumps(sys.argv[1:]))\n')
        prebuilt = kit / "prebuilt/CrimePatrol.sfc"
        fallback = kit / "distribution/CrimePatrol.sfc"
        prebuilt.touch()
        fallback.touch()
        env = dict(os.environ, CP_NO_PAUSE="1", VIRTUAL_ENV=sys.prefix,
                   PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"])

        def run(launcher, *args):
            subprocess.run(["cmd.exe", "/d", "/v:off", "/c", "call",
                            str(kit / launcher), *args],
                           cwd=self.base, env=env, check=True, timeout=30)
            return json.loads((kit / "args.json").read_text())

        args = run("BuildMovies.cmd")
        self.assertEqual(Path(args[1]), kit / "data/crimepack/Crime Patrol")
        self.assertEqual(kit / args[5], prebuilt)
        self.assertEqual(args[::2], ["--media", "--output", "--rom", "--workers", "--cache"])
        self.assertEqual(kit / args[3], kit / "movies")
        self.assertEqual(args[7], "4")
        self.assertEqual(args[9], ".campaign-cache")
        prebuilt.unlink()
        args = run("BuildMovies.cmd", self.media.name)
        self.assertEqual(Path(args[1]), self.media)
        self.assertEqual(kit / args[5], fallback)
        args = run("TryStore.cmd", self.media.name)
        self.assertEqual(Path(args[1]), self.media)
        self.assertEqual(args[3], "store-test")
        self.assertEqual(args[8:], ["--cache", ".campaign-cache", "--store-only"])
        args = run("ListMovies.cmd", str(self.media))
        self.assertEqual(args[0], "inventory")
        self.assertEqual(Path(args[1]), self.media)
        self.assertEqual(kit / args[3], kit / "CrimePatrol-files.json")


if __name__ == "__main__":
    unittest.main()
