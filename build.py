#!/usr/bin/env python3
"""Builds dist/<appid>_x86_64.deb and dist/<appid>_aarch64.deb without dpkg.

  python3 build.py              build and check both packages
  python3 build.py --release    same, but fail while anything is left to fill in
  python3 build.py --check X    check an existing .deb
"""
from __future__ import annotations

import argparse
import bz2
import configparser
import hashlib
import io
import json
import lzma
import os
import re
import sys
import tarfile
import xml.etree.ElementTree as ElementTree
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARCHITECTURES = {"x86_64": "amd64", "aarch64": "arm64"}     # TOS name: Debian name
SCRIPTS = ("preinst", "postinst", "prerm", "postrm")
WEB_FILES = ("index.html", "app.js", "styles.css")
# Not used at run time: the page and the files below lie in the app folder from the start.
DOCUMENTS = ("LICENSE", "PRIVACY.md")
MODULES = ("scanner.py", "store.py", "growth.py", "forecast.py")
LANGUAGES = ("zh-cn zh-hk en-us ko-kr ja-jp de-de fr-fr it-it es-es hu-hu pl-pl tr-tr ru-ru pt-pt "
             "cs-cz da-dk nl-nl nb-no sv-se el-gr ro-ro th-th vi-vn id-id ar-sa he-il").split()
# Every timestamp in the packages. Set SOURCE_DATE_EPOCH to use another one.
MTIME = int(os.environ.get("SOURCE_DATE_EPOCH", "1798070400"))


# Building ------------------------------------------------------------------------
def make_tar(files: dict) -> bytes:
    """files: {path: (mode, bytes)}. Adds parent folders; everything is root:root."""
    folders = {"."}
    for path in files:
        folders.update(str(p) for p in Path(path).parents)
    entries = [(name, None) for name in folders] + list(files.items())
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.GNU_FORMAT) as tar:
        for name, item in sorted(entries, key=lambda e: e[0]):
            info = tarfile.TarInfo("./" if name == "." else "./" + name)
            info.mtime, info.uname, info.gname = MTIME, "root", "root"
            if item is None:
                info.type, info.mode = tarfile.DIRTYPE, 0o755
                tar.addfile(info)
            else:
                info.mode, info.size = item[0], len(item[1])
                tar.addfile(info, io.BytesIO(item[1]))
    return out.getvalue()


def make_ar(members: list) -> bytes:
    out = b"!<arch>\n"
    for name, content in members:
        out += f"{name:<16}{MTIME:<12}{0:<6}{0:<6}{'100644':<8}{len(content):<10}`\n".encode()
        out += content + b"\n" * (len(content) % 2)
    return out


def config_ini(app: dict, platform: str) -> str:
    return json.dumps({
        "id": app["id"], "icon": f"/images/icons/{app['id']}.svg", "publisher": app["publisher"],
        "exec": True, "type": "iframe", "path": f"/{app['id']}/", "resize": True, "maxmin": True,
        "width": 1180, "height": 680, "help": app["homepage"] + "#readme",
        "version": app["version"], "beta": False, "low_version": "TOS7.0",
        "category": ["Utilities"], "relation": [], "platform": platform,
        "official": app["homepage"], "application_type": "deb", "system_id": app["id"],
        "package": app["id"], "user": app["id"], "allow_open_in_mobile": False,
    }, indent=2, ensure_ascii=False) + "\n"


def lang_file(app: dict, texts: dict) -> str:
    out = []
    for tag in LANGUAGES:
        descript, release_note, important = texts[tag]
        out.append(f'[{tag}]\nname = "{app["name"]}"\nauth = "{app["publisher"]}"\n'
                   f'descript = "{descript}"\nrelease_note = "{release_note}"\n'
                   f'important = "{important}"\n')
    return "\n".join(out)


def control(app: dict, platform: str, installed_bytes: int) -> str:
    return f"""Package: {app["id"]}
Version: {app["version"]}
Architecture: {ARCHITECTURES[platform]}
Section: utils
Priority: optional
Maintainer: {app["publisher"]} <{app["email"]}>
Installed-Size: {installed_bytes // 1024 + 1}
Depends: python3 (>= 3.10), systemd
Homepage: {app["homepage"]}
Description: Shows which folders grew and when a volume may fill up
 SpaceTrend scans the shared folders it may read once a day, read-only, and
 keeps a history of folder sizes. It shows what grew over 1, 7 and 30 days,
 which large files caused it, and estimates when a volume fills up.
"""


def load_app() -> dict:
    return json.loads((HERE / "packaging/app.json").read_text("utf-8"))


def build(app: dict, platform: str) -> bytes:
    def text(path: str) -> bytes:
        content = (HERE / path).read_text("utf-8")
        return content.replace("@APPID@", app["id"]).replace("@VERSION@", app["version"]).encode()

    base = f"usr/local/{app['id']}/"
    web = make_tar({name: (0o644, text(f"webui/{name}")) for name in WEB_FILES})
    texts = json.loads(text("packaging/lang.json"))
    files = {
        "config.ini": (0o644, config_ini(app, platform).encode()),
        f"{app['id']}.lang": (0o644, lang_file(app, texts).encode()),
        f"images/icons/{app['id']}.svg": (0o644, text("packaging/icon.svg")),
        f"init.d/{app['id']}.service": (0o644, text("packaging/app.service")),
        "webui.bz2": (0o644, bz2.compress(web, 9)),
        "bin/spacetrend": (0o755, text("src/spacetrend.py")),
        **{name: (0o644, text(name)) for name in DOCUMENTS},
        # The same files as in webui.bz2, which TOS requires: the page does not depend on unpacking.
        **{name: (0o644, text(f"webui/{name}")) for name in WEB_FILES},
        **{f"bin/{name}": (0o644, text(f"src/{name}")) for name in MODULES},
    }
    files = {base + name: item for name, item in files.items()}
    sums = "".join(f"{hashlib.md5(content).hexdigest()}  {name}\n"
                   for name, (_, content) in sorted(files.items()))
    meta = {"control": (0o644, control(app, platform, sum(len(c) for _, c in files.values())).encode()),
            "md5sums": (0o644, sums.encode()),
            **{name: (0o755, text(f"packaging/{name}")) for name in SCRIPTS}}
    return make_ar([("debian-binary", b"2.0\n"),
                    ("control.tar.xz", lzma.compress(make_tar(meta), preset=6)),
                    ("data.tar.xz", lzma.compress(make_tar(files), preset=6))])


# Checking: re-creates the automatic TOS checks and the rules in the guide -------------
def read_ar(content: bytes) -> list:
    if content[:8] != b"!<arch>\n":
        raise ValueError("not an ar archive")
    members, at = [], 8
    while at < len(content):
        header = content[at:at + 60]
        if len(header) < 60 or header[58:] != b"`\n":
            raise ValueError("damaged ar header")
        size = int(header[48:58])
        members.append((header[:16].decode().strip(), content[at + 60:at + 60 + size]))
        at += 60 + size + size % 2
    return members


def read_tar(content: bytes) -> dict:
    """{path without ./: (TarInfo, bytes)}"""
    with tarfile.open(fileobj=io.BytesIO(content)) as tar:
        return {re.sub(r"^\./?", "", m.name): (m, tar.extractfile(m).read() if m.isfile() else b"")
                for m in tar}


def check_icon(content: bytes) -> list:
    problems = []
    if len(content) > 50 * 1024:
        problems.append("icon: larger than 50 KB")
    if re.search(rb"<!DOCTYPE|<!ENTITY", content, re.I):
        problems.append("icon: DOCTYPE or ENTITY")
    try:
        nodes = list(ElementTree.fromstring(content).iter())
    except ElementTree.ParseError:
        return problems + ["icon: not valid XML"]
    if len(nodes) > 50:
        problems.append("icon: more than 50 tags")
    for node in nodes:
        if node.tag.split("}")[-1] in ("script", "foreignObject", "iframe", "object", "embed"):
            problems.append("icon: forbidden tag")
        for name, value in node.attrib.items():
            name = name.split("}")[-1].lower()
            if name.startswith("on"):
                problems.append("icon: event attribute")
            if name == "href" and re.match(r"\s*(javascript|vbscript|file|ftp|about|blob):", value, re.I):
                problems.append("icon: forbidden link")
    return problems


def check_package(content: bytes, platform: str, app_id: str) -> list:
    """Problems found in a finished .deb; an empty list means all checks passed."""
    problems = []

    def expect(condition, message):
        if not condition:
            problems.append(message)

    try:
        members = read_ar(content)
        names = [name for name, _ in members]
        expect(names == ["debian-binary", "control.tar.xz", "data.tar.xz"], "ar members")
        parts = dict(members)
        expect(parts["debian-binary"] == b"2.0\n", "debian-binary content")
        meta = read_tar(lzma.decompress(parts["control.tar.xz"]))
        data = read_tar(lzma.decompress(parts["data.tar.xz"]))
    except (ValueError, KeyError, lzma.LZMAError, tarfile.TarError) as error:
        return [f"package cannot be read: {error}"]

    base = f"usr/local/{app_id}/"
    for required in ("config.ini", f"{app_id}.lang", f"images/icons/{app_id}.svg",
                     f"init.d/{app_id}.service", "webui.bz2", "bin/spacetrend", "PRIVACY.md", *WEB_FILES):
        expect(base + required in data, f"missing file: {required}")
    if problems:
        return problems

    for info, _ in list(meta.values()) + list(data.values()):
        expect((info.uid, info.gid, info.uname, info.gname) == (0, 0, "root", "root"),
               f"owner of {info.name}")
        expect(info.isdir() or info.isfile(), f"type of {info.name}")
        wanted = 0o755 if info.isdir() or info.name in ["./" + s for s in SCRIPTS] \
            or info.name == f"./{base}bin/spacetrend" else 0o644
        expect(info.mode == wanted, f"mode of {info.name}")
    for name, (info, _) in data.items():
        expect((base.startswith(name + "/") and info.isdir()) or name == "" or name.startswith(base)
               or name + "/" == base, f"path outside the app folder: {name}")
        expect(name == "" or str(Path(name).parent) in data or "/" not in name,
               f"missing parent folder of {name}")

    # config.ini
    try:
        config = json.loads(data[base + "config.ini"][1].decode("utf-8"))
    except ValueError:
        return problems + ["config.ini is not valid JSON"]
    for field, kind in {"id": str, "icon": str, "publisher": str, "exec": bool, "version": str,
                        "low_version": str, "help": str, "category": list, "platform": str,
                        "application_type": str, "user": str}.items():
        expect(isinstance(config.get(field), kind) and config[field] != "", f"config.ini: {field}")
    expect(re.fullmatch(r"(?!tos)[a-z][a-z0-9-]{0,49}", app_id), "app id format")
    for field, value in {"id": app_id, "package": app_id, "system_id": app_id, "user": app_id,
                         "path": f"/{app_id}/", "icon": f"/images/icons/{app_id}.svg",
                         "platform": platform, "application_type": "deb", "type": "iframe"}.items():
        expect(config.get(field) == value, f"config.ini: {field} should be {value}")
    expect("open_path" not in config, "config.ini: open_path next to type")
    expect(config["user"] != "root", "runs as root")
    expect(re.fullmatch(r"\d+(\.\d+)+", config["version"]), "config.ini: version format")
    expect(1 <= len(config["category"]) <= 3, "config.ini: category count")

    # control
    fields = dict(re.findall(r"^([A-Z][\w-]*): (.*)$", meta["control"][1].decode(), re.M))
    expect(fields.get("Package") == app_id, "control: Package")
    expect(fields.get("Version") == config["version"], "control: Version differs from config.ini")
    expect(fields.get("Architecture") == ARCHITECTURES[platform], "control: Architecture")
    expect("python3 (>= 3.10)" in fields.get("Depends", ""), "control: Depends")
    expect(max(map(len, meta["control"][1].decode().splitlines())) <= 81, "control: line too long")

    # language file
    lang_bytes = data[base + f"{app_id}.lang"][1]
    expect(not lang_bytes.startswith(b"\xef\xbb\xbf"), "language file has a BOM")
    lang = configparser.ConfigParser(interpolation=None)
    lang.read_string(lang_bytes.decode("utf-8"))
    expect(set(lang.sections()) == set(LANGUAGES), "language sections")
    for tag in lang.sections():
        for key, limit in {"name": 64, "auth": 64, "descript": 512, "important": 512}.items():
            value = lang[tag].get(key, "").strip('"').strip()
            expect(value or key == "important", f"language {tag}: {key} is empty")
            expect(len(value) <= limit, f"language {tag}: {key} longer than {limit}")
            expect("<" not in value and '"' not in value, f"language {tag}: markup in {key}")

    problems += check_icon(data[base + f"images/icons/{app_id}.svg"][1])

    # service and scripts
    unit = data[base + f"init.d/{app_id}.service"][1].decode()
    for line in (f"User={app_id}", f"Group={app_id}", "NoNewPrivileges=true", "ProtectSystem=strict",
                 "ProtectHome=true", "TimeoutStartSec=30", "TimeoutStopSec=10",
                 f"WorkingDirectory=/usr/local/{app_id}", "RestrictAddressFamilies=AF_UNIX",
                 f"ExecStart=/usr/local/{app_id}/bin/spacetrend",
                 f"ReadWritePaths=/usr/local/{app_id}/data /usr/local/{app_id}/logs -/var/api"):
        expect(line in unit.splitlines(), f"unit: {line}")
    expect(not re.search(r"^(Restart|RestartSec|PrivateTmp|AmbientCapabilities)=", unit, re.M),
           "unit: forbidden setting")
    for name in SCRIPTS:
        script = meta[name][1].decode() if name in meta else ""
        expect(script.startswith("#!/bin/bash\n") and "\nset -e\n" in script
               and script.endswith("exit 0\n"), f"script {name}")
        code = re.sub(r"^\s*#.*$", "", script, flags=re.M)
        expect(not re.search(r"\b(useradd|adduser|userdel|curl|wget|pip|apt|apt-get)\b|/etc/", code),
               f"script {name}: forbidden command")

    # text files and page
    web = read_tar(bz2.decompress(data[base + "webui.bz2"][1]))
    expect(set(web) == {"", *WEB_FILES}, "webui.bz2 content")
    expect(all(web[name][1] == data[base + name][1] for name in WEB_FILES if name in web),
           "webui.bz2 differs from the page in the app folder")
    for name, (_, body) in {**meta, **data, **web}.items():
        if not name.endswith(".bz2"):
            expect(b"\r" not in body, f"CRLF line ending in {name}")
            expect(not re.search(rb"@(APPID|VERSION)@", body), f"unfilled placeholder in {name}")
            expect(b"/Volume1" not in body or name.endswith(("app.js", ".py", "bin/spacetrend")),
                   f"hard-coded volume in {name}")
    return problems


def unfinished(app: dict, readme: str, changelog: str) -> list:
    """What still has to be filled in before the packages may be submitted."""
    problems = [f"packaging/app.json: {key} is still a CHANGE-ME value"
                for key, value in app.items() if "change-me" in value.lower()]
    for name, text in (("README.md", readme), ("CHANGELOG.md", changelog)):
        problems += [f'{name} still says "{phrase}"' for phrase in
                     ("not submitted", "to be added", "not released yet") if phrase in text]
    if f"/usr/local/{app['id']}/" not in readme:
        problems.append(f"README.md does not name /usr/local/{app['id']}/")
    return problems


def placeholders(content: bytes) -> list:
    """Files in a finished .deb that still contain CHANGE-ME values."""
    parts = dict(read_ar(content))
    files = {**read_tar(lzma.decompress(parts["control.tar.xz"])),
             **read_tar(lzma.decompress(parts["data.tar.xz"]))}
    return [f"CHANGE-ME value in {name}: do not submit this package"
            for name, (_, body) in files.items() if b"change-me" in body.lower()]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=str(HERE / "dist"))
    parser.add_argument("--release", action="store_true")
    parser.add_argument("--check", metavar="DEB")
    args = parser.parse_args()
    app = load_app()

    if args.check:
        platform = next((p for p in ARCHITECTURES if p in Path(args.check).name), "x86_64")
        content = Path(args.check).read_bytes()
        problems = check_package(content, platform, app["id"]) or placeholders(content)
        print("\n".join(problems) or "all checks passed")
        return bool(problems)

    todo = unfinished(app, *((HERE / name).read_text("utf-8")
                             for name in ("README.md", "CHANGELOG.md")))
    if todo:
        print(f"{'ERROR' if args.release else 'WARNING'}: do not submit these packages yet:\n  "
              + "\n  ".join(todo))
        if args.release:
            return 1
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for platform in ARCHITECTURES:
        content = build(app, platform)
        problems = check_package(content, platform, app["id"])
        if problems:
            print("\n".join(problems))
            return 1
        name = f"{app['id']}_{platform}.deb"
        digest = hashlib.sha256(content).hexdigest()
        (out / name).write_bytes(content)
        (out / f"{name}.sha256").write_text(f"{digest}  {name}\n")
        print(f"{out / name}  {len(content)} bytes  sha256 {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
