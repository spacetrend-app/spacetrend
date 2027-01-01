import ast
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

from helpers import NasCase, ROOT
import build


class PackageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = build.load_app()
        cls.debs = {p: build.build(cls.app, p) for p in build.ARCHITECTURES}

    def part(self, platform, name):
        members = dict(build.read_ar(self.debs[platform]))
        return build.read_tar(build.lzma.decompress(members[name]))

    def test_both_packages_pass_every_check(self):
        for platform, content in self.debs.items():
            self.assertEqual(build.check_package(content, platform, self.app["id"]), [])

    def test_building_twice_gives_the_same_bytes(self):
        self.assertEqual(build.build(self.app, "x86_64"), self.debs["x86_64"])

    def test_the_packages_differ_only_in_the_architecture(self):
        intel, arm = (self.part(p, "data.tar.xz") for p in build.ARCHITECTURES)
        self.assertEqual({n for n in intel if intel[n][1] != arm[n][1]},
                         {f"usr/local/{self.app['id']}/config.ini"})
        for platform, debian in build.ARCHITECTURES.items():
            self.assertIn(f"Architecture: {debian}\n",
                          self.part(platform, "control.tar.xz")["control"][1].decode())

    def test_layout_owner_and_modes(self):
        content = self.debs["x86_64"]
        self.assertEqual(content[:8] + content[8:24], b"!<arch>\ndebian-binary   ")
        base = f"usr/local/{self.app['id']}/"
        data = self.part("x86_64", "data.tar.xz")
        self.assertEqual({n[len(base):]: oct(i.mode) for n, (i, _) in data.items() if i.isfile()}, {
            "LICENSE": "0o644", "PRIVACY.md": "0o644", "index.html": "0o644", "app.js": "0o644",
            "styles.css": "0o644", "bin/forecast.py": "0o644", "bin/growth.py": "0o644",
            "bin/scanner.py": "0o644", "bin/spacetrend": "0o755", "bin/store.py": "0o644",
            "config.ini": "0o644", "webui.bz2": "0o644", f"{self.app['id']}.lang": "0o644",
            f"images/icons/{self.app['id']}.svg": "0o644",
            f"init.d/{self.app['id']}.service": "0o644"})
        for info, _ in data.values():
            self.assertEqual((info.uid, info.gid, info.uname, info.gname), (0, 0, "root", "root"))
            self.assertTrue(info.name.startswith("./") or info.name == ".")

    def test_md5sums_match(self):
        data = self.part("aarch64", "data.tar.xz")
        lines = self.part("aarch64", "control.tar.xz")["md5sums"][1].decode().splitlines()
        self.assertEqual({line[34:]: line[:32] for line in lines},
                         {n: build.hashlib.md5(c).hexdigest() for n, (i, c) in data.items() if i.isfile()})

    def test_the_checker_notices_mistakes(self):
        good = self.debs["x86_64"]
        self.assertIn("config.ini: platform should be aarch64",
                      build.check_package(good, "aarch64", self.app["id"]))
        self.assertTrue(build.check_package(good[:-100], "x86_64", self.app["id"]))
        for wrong in ({"id": "tosapp"}, {"version": "1.0-beta"}, {"publisher": ""}):
            app = {**self.app, **wrong}
            self.assertTrue(build.check_package(build.build(app, "x86_64"), "x86_64", app["id"]), wrong)
        for icon in (b"<svg", b"<svg><script/></svg>", b"<svg onload='x'/>", b"<!DOCTYPE svg><svg/>",
                     b"<svg><a href='javascript:x'/></svg>", b"<svg>" + b"<g/>" * 50 + b"</svg>"):
            self.assertTrue(build.check_icon(icon), icon)

    def test_other_app_ids_are_carried_through(self):
        app = {**self.app, "id": "dev-spacetrend"}
        self.assertEqual(build.check_package(build.build(app, "x86_64"), "x86_64", app["id"]), [])

    def test_release_build_refuses_placeholders(self):
        unfinished = "change-me" in json.dumps(self.app).lower()
        result = subprocess.run([sys.executable, "build.py", "--release", "--out", "/nonexistent/x"],
                                cwd=ROOT, capture_output=True, text=True)
        if unfinished:
            self.assertEqual(result.returncode, 1)
            self.assertIn("CHANGE-ME", result.stdout)

    def test_release_needs_a_finished_readme_and_changelog(self):
        app = {**self.app, "publisher": "Example", "email": "a@example.org",
               "homepage": "https://example.org/x"}
        self.assertEqual(build.unfinished(app, f"/usr/local/{app['id']}/", "1.0.0"), [])
        for readme, changelog in (("Status: not submitted", ""), ("(address to be added)", ""),
                                  ("", "1.0.0 (not released yet)")):
            self.assertTrue(build.unfinished(app, f"/usr/local/{app['id']}/ {readme}", changelog))
        self.assertTrue(build.unfinished({**app, "id": "dev-x"}, f"/usr/local/{app['id']}/", ""))
        self.assertEqual(build.placeholders(build.build(app, "x86_64")), [])
        named = {**app, "publisher": "CHANGE-ME"}
        self.assertTrue(build.placeholders(build.build(named, "x86_64")))

    def test_only_the_standard_library_and_no_network_client(self):
        own = {"scanner", "store", "growth", "forecast"}
        for path in (ROOT / "src").glob("*.py"):
            tree = ast.parse(path.read_text("utf-8"), feature_version=(3, 10))
            names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
            names |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
            tops = {name.split(".")[0] for name in names}
            known = getattr(sys, "stdlib_module_names", tops)       # new in Python 3.10
            self.assertLessEqual(tops - own, set(known), path.name)
            self.assertFalse(names & {"socket", "ssl", "urllib.request", "http.client", "smtplib",
                                      "ftplib", "subprocess", "ctypes"}, path.name)

    def test_the_page_loads_nothing_from_elsewhere(self):
        for path in (ROOT / "webui").iterdir():
            text = path.read_text("utf-8").replace("http://www.w3.org/2000/svg", "")
            self.assertNotRegex(text, r"https?://|innerHTML|eval\(", path.name)

    def test_both_page_languages_have_the_same_texts(self):
        source = (ROOT / "webui/app.js").read_text("utf-8")
        english, chinese = (re.search(rf"^  {code}: {{$(.*?)^  }},$", source, re.M | re.S)[1]
                            for code in ("en", "zh"))

        def texts(block):
            return {key: sorted(set(re.findall(r"{\d}", value)))
                    for key, value in re.findall(r'(\w+): "((?:[^"\\]|\\.)*)"', block)}
        self.assertEqual(texts(english), texts(chinese))
        self.assertGreater(len(texts(english)), 60)


class PrivacyTest(unittest.TestCase):
    def test_the_policy_names_the_limits_the_program_uses(self):
        store = (ROOT / "src/store.py").read_text("utf-8")
        days, samples = (re.search(rf"^{n} = (\d+)", store, re.M)[1]
                         for n in ("KEEP_SCAN_DAYS", "KEEP_SAMPLE_DAYS"))
        english, chinese = (ROOT / "PRIVACY.md").read_text("utf-8").split("\n---\n")
        for text, unit in ((english, " days"), (chinese, " 天")):
            self.assertTrue(days + unit in text and samples + unit in text and "200 MB" in text)
            self.assertEqual(len(re.findall(r"^## \d", text, re.M)), 7)
        page = (ROOT / "webui/app.js").read_text("utf-8")
        for text in (f"{days} days", f"{samples} days", f"{days} 天", f"{samples} 天"):
            self.assertIn(text, page)

    def test_every_store_language_has_its_own_texts_within_the_limit(self):
        texts = json.loads((ROOT / "packaging/lang.json").read_text("utf-8"))
        self.assertEqual(len(texts), 26)
        for part in range(3):
            self.assertEqual(len({item[part] for item in texts.values()}), 26)
        for code, (about, news, important) in texts.items():
            self.assertLessEqual(max(map(len, (about, news, important.replace("@APPID@", "spacetrend")))), 512, code)


class LifecycleTest(NasCase):
    """Runs the maintainer scripts in a throwaway prefix with a fake systemctl."""

    def setUp(self):
        super().setUp()
        self.app = build.load_app()
        self.log = self.folder / "calls"
        self.prefix = self.folder / "system"
        tools = self.folder / "tools"
        tools.mkdir()
        for name in ("systemctl", "chown"):
            (tools / name).write_text(f'#!/bin/bash\necho "{name} $*" >> "{self.log}"\n')
            (tools / name).chmod(0o755)
        # macOS has no "readlink -m"
        (tools / "readlink").write_text(f'#!/bin/bash\nexec "{sys.executable}" -c '
                                        '"import os,sys; print(os.path.realpath(sys.argv[1]))" "${@: -1}"\n')
        (tools / "readlink").chmod(0o755)
        self.tools = tools
        self.env = {"PATH": f"{tools}:/usr/bin:/bin"}
        members = dict(build.read_ar(build.build(self.app, "x86_64")))
        self.scripts = build.read_tar(build.lzma.decompress(members["control.tar.xz"]))
        self.base = self.prefix / "usr/local" / self.app["id"]
        self.files = {self.prefix / n: item for n, item in
                      build.read_tar(build.lzma.decompress(members["data.tar.xz"])).items()}

    def run_script(self, name, *args):
        text = self.scripts[name][1].decode()
        text = text.replace("/usr/local", f"{self.prefix}/usr/local").replace("/var/api", f"{self.prefix}/var/api")
        text = text.replace("/Volume", f"{self.prefix}/Volume")
        self.log.write_text("")
        subprocess.run(["/bin/bash", "-c", text, name, *args], check=True, env=self.env)
        return self.log.read_text().splitlines()

    def unpack(self):
        for path, (info, content) in self.files.items():
            if info.isfile():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)

    def test_install_upgrade_remove_purge(self):
        unit = self.app["id"] + ".service"
        self.run_script("preinst", "install")
        self.assertTrue((self.base / "data").is_dir() and (self.prefix / "var/api").is_dir())
        self.unpack()
        calls = self.run_script("postinst", "configure", "")
        user = f"{self.app['id']}:{self.app['id']}"
        self.assertEqual(calls, [f"chown -RH root:root {self.base}",
                                 f"chown -Rh {user} {self.base}/data {self.base}/logs",
                                 "systemctl daemon-reload", f"systemctl cat {unit}",
                                 f"systemctl enable {unit}", f"systemctl reset-failed {unit}",
                                 f"systemctl restart {unit}"])
        for name in ("data", "logs"):
            self.assertEqual((self.base / name).stat().st_mode & 0o777, 0o700)
        self.assertTrue((self.base / "index.html").is_file())

        history = self.base / "data/spacetrend.db"
        history.write_text("history")
        self.assertEqual(self.run_script("prerm", "upgrade", "1.0.1"), [f"systemctl stop {unit}"])
        self.run_script("preinst", "upgrade", "1.0.0")
        self.run_script("postrm", "upgrade", "1.0.1")
        self.assertTrue((self.base / "index.html").is_file())
        self.assertIn(f"systemctl restart {unit}", self.run_script("postinst", "configure", "1.0.0"))

        self.assertEqual(self.run_script("prerm", "remove"),
                         [f"systemctl stop {unit}", f"systemctl disable {unit}",
                          f"systemctl disable --runtime {unit}"])
        for path, (info, _) in self.files.items():
            if info.isfile():
                path.unlink()
        self.run_script("postrm", "remove")
        self.assertFalse(self.base.exists())        # nothing stays behind, not even the history
        self.run_script("postrm", "purge")

    def test_an_unregistered_unit_is_linked_until_the_next_restart(self):
        (self.tools / "systemctl").write_text(
            f'#!/bin/bash\necho "systemctl $*" >> "{self.log}"\n[ "$1" != cat ]\n')
        self.run_script("preinst", "install")
        self.unpack()
        self.assertIn(f"systemctl link --runtime {self.base}/init.d/{self.app['id']}.service",
                      self.run_script("postinst", "configure", ""))

    def test_failing_tools_do_not_stop_installation_or_removal(self):
        for name in ("systemctl", "chown"):
            (self.tools / name).write_text(f'#!/bin/bash\necho "{name} $*" >> "{self.log}"\nexit 1\n')
        self.run_script("preinst", "install")
        self.unpack()
        self.run_script("postinst", "configure", "")
        self.run_script("prerm", "remove")
        self.run_script("postrm", "remove")
        self.assertFalse(self.base.exists())

    def test_removal_also_cleans_the_volume_after_dpkg_dropped_the_link(self):
        real = self.prefix / "Volume1/@apps" / self.app["id"]
        other = self.prefix / "Volume1/@apps/other/data"
        for folder in (real / "data", real / "logs", other):
            folder.mkdir(parents=True)
        (real / "index.html").write_text("page")
        (real / "data/spacetrend.db").write_text("history")
        self.run_script("postrm", "upgrade", "1.0.1")
        self.assertTrue((real / "index.html").exists())
        self.base.parent.mkdir(parents=True)
        self.base.symlink_to(real)
        self.run_script("postrm", "remove")
        self.assertFalse(real.exists() or self.base.is_symlink())
        self.run_script("postrm", "purge")
        self.assertTrue(other.is_dir())

    def test_the_data_folder_is_handed_over_through_a_linked_app_folder(self):
        groups = [g for g in os.getgroups() if g != os.stat(self.folder).st_gid]
        if not groups:
            self.skipTest("needs a second group")
        # Without root the owner cannot change, so the real tool changes the group instead.
        (self.tools / "chown").write_text(
            f'#!/bin/bash\noptions=$1; shift 2\nexec chgrp "$options" {groups[0]} "$@"\n')
        real = self.prefix / "Volume1/@apps" / self.app["id"]
        real.mkdir(parents=True)
        self.base.parent.mkdir(parents=True)
        self.base.symlink_to(real)
        self.run_script("preinst", "install")
        self.unpack()
        self.run_script("postinst", "configure", "")
        for name in ("data", "logs", "config.ini", "bin/spacetrend"):
            self.assertEqual((real / name).stat().st_gid, groups[0], name)

    def test_missing_folders_do_not_stop_the_installation(self):
        (self.prefix / "var").mkdir(parents=True)
        (self.prefix / "var/api").symlink_to(self.prefix / "missing/api")
        self.base.parent.mkdir(parents=True)
        self.base.symlink_to(self.prefix / "Volume1/@apps" / self.app["id"])
        self.run_script("preinst", "install")
        self.unpack()
        calls = self.run_script("postinst", "configure", "")
        self.assertIn(f"systemctl restart {self.app['id']}.service", calls)
        self.assertTrue((self.prefix / "missing/api").is_dir())
        self.assertTrue((self.base / "index.html").is_file())

    def test_an_aborted_upgrade_or_removal_starts_the_service_again(self):
        unit = self.app["id"] + ".service"
        for action in ("abort-upgrade", "abort-remove", "abort-deconfigure"):
            self.assertEqual(self.run_script("postinst", action, "1.0.1"),
                             [f"systemctl enable {unit}", f"systemctl start {unit}"])


if __name__ == "__main__":
    unittest.main()
