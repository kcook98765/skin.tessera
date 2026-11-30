#!/usr/bin/env python3
"""Validate Tessera and build deterministic Kodi install ZIPs."""

import argparse
import re
import subprocess
import sys
from hashlib import file_digest
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree.ElementTree import ParseError, parse
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
COMPANION, SKIN = ADDONS = ("script.tessera.layout", "skin.tessera")
EXCLUDED = {"__pycache__", ".pytest_cache"}
REQUIRED = {
    COMPANION: {"addon.xml", "LICENSE", "default.py", "add_to_tessera.py",
                "resources/lib/launcher.py", "resources/skins/Default/1080i/TesseraHome.xml"},
    SKIN: {"addon.xml", "LICENSE.txt", "GPL-2.0.txt", "NOTICE.md", "xml/Home.xml",
           "xml/Includes.xml", "language/resource.language.en_gb/strings.po"},
}
ASSET_TAGS = {"icon", "fanart", "screenshot", "banner", "clearlogo"}


def check_path(name):
    if (any(part in {"", ".", ".."} for part in name.split("/"))
            or any(char in "\\:" or ord(char) < 32 for char in name)):
        raise ValueError(f"Unsafe package path: {name!r}")


def source_files(source):
    files = {}
    if source.is_symlink() or not source.is_dir():
        raise ValueError(f"Expected a real add-on directory: {source}")
    for path in sorted(source.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Unexpected symlink: {path}")
        relative = path.relative_to(source)
        if path.is_dir() or path.suffix in {".pyc", ".pyo"} or EXCLUDED.intersection(relative.parts):
            continue
        if not path.is_file():
            raise ValueError(f"Expected a regular file: {path}")
        name = relative.as_posix()
        check_path(name)
        files[name] = path
    return files


def validate_sources(root):
    manifests, sources = {}, {}
    for addon_id in ADDONS:
        files = sources[addon_id] = source_files(root / addon_id)
        missing = REQUIRED[addon_id] - files.keys()
        if missing:
            raise ValueError(f"{addon_id}: missing required files: {', '.join(sorted(missing))}")
        try:
            manifest = manifests[addon_id] = parse(files["addon.xml"]).getroot()
        except ParseError as error:
            raise ValueError(f"{addon_id}/addon.xml: {error}") from error
        if manifest.tag != "addon" or manifest.get("id") != addon_id:
            raise ValueError(f"{addon_id}/addon.xml: expected <addon> with ID {addon_id}")
        if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", manifest.get("version", "")):
            raise ValueError(f"{addon_id}/addon.xml: expected a numeric major.minor.patch version")
        for assets in manifest.findall("extension[@point='xbmc.addon.metadata']/assets"):
            for asset in assets:
                if asset.tag not in ASSET_TAGS or len(asset):
                    raise ValueError(f"{addon_id}: unsupported metadata asset: {asset.tag}")
                name = (asset.text or "").strip()
                check_path(name)
                if name not in files:
                    raise ValueError(f"{addon_id}: missing metadata asset: {name}")

    version = manifests[SKIN].attrib["version"]
    if manifests[COMPANION].attrib["version"] != version:
        raise ValueError("Skin and companion manifest versions must match")
    imports = manifests[SKIN].findall(f"requires/import[@addon='{COMPANION}']")
    if (len(imports) != 1 or imports[0].get("version") != version
            or imports[0].get("optional", "false") != "false"):
        raise ValueError(f"{SKIN}: expected one required {COMPANION} dependency at version {version}")
    return version, sources


def validate_archive(output, addon_id, files):
    expected = {f"{addon_id}/{name}" for name in files}
    with ZipFile(output) as package:
        names = [entry.orig_filename for entry in package.infolist()]
        for name in names:
            check_path(name)
        if len(names) != len(set(names)) or set(names) != expected:
            raise ValueError(f"{output.name}: ZIP entries do not match the {addon_id}/ source files")
        corrupt = package.testzip()
        if corrupt:
            raise ValueError(f"{output.name}: corrupt archive entry: {corrupt}")


def archive(output, addon_id, files):
    with ZipFile(output, "w") as package:
        for name, path in files.items():
            entry = ZipInfo(f"{addon_id}/{name}", (2026, 11, 29, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            package.writestr(entry, path.read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=9)
    validate_archive(output, addon_id, files)


def sha256(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def verify_checksums(destination, names):
    lines = (destination / "SHA256SUMS").read_text(encoding="ascii").splitlines()
    entries = {}
    for line in lines:
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        if not match or match[2] not in names or match[2] in entries:
            raise ValueError(f"Invalid SHA256SUMS entry: {line!r}")
        entries[match[2]] = match[1]
    if entries.keys() != set(names):
        raise ValueError("SHA256SUMS must list both ZIPs exactly once")
    for name, digest in entries.items():
        if sha256(destination / name) != digest:
            raise ValueError(f"SHA256SUMS mismatch: {name}")


def build(root, output_dir):
    version, sources = validate_sources(root)
    destination = output_dir / f"tessera-{version}"
    try:
        destination.mkdir(parents=True)
    except FileExistsError as error:
        raise ValueError(f"Output already exists: {destination}; choose a fresh --output-dir") from error
    names = []
    for addon_id, files in sources.items():
        name = f"{addon_id}-{version}.zip"
        archive(destination / name, addon_id, files)
        names.append(name)
    checksums = "".join(f"{sha256(destination / name)}  {name}\n" for name in names)
    (destination / "SHA256SUMS").write_text(checksums, encoding="ascii", newline="\n")
    verify_checksums(destination, names)
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="run tests and verify two temporary builds")
    mode.add_argument("--output-dir", type=Path, default=ROOT / "dist", help="parent of the versioned build directory")
    args = parser.parse_args()
    try:
        if args.check:
            validate_sources(ROOT)
            # Fail rather than silently skipping the artwork regression tests.
            import_module("PIL.Image")

            subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"],
                           cwd=ROOT, check=True)
            with TemporaryDirectory(dir=ROOT) as temporary:
                first = build(ROOT, Path(temporary) / "first")
                second = build(ROOT, Path(temporary) / "second")
                checksums = (first / "SHA256SUMS").read_bytes()
                if checksums != (second / "SHA256SUMS").read_bytes():
                    raise ValueError("Repeated builds produced different ZIP checksums")
                print(checksums.decode("ascii"), end="")
                print("Both temporary builds validated and produced identical checksums.")
        else:
            destination = build(ROOT, args.output_dir)
            print(f"Built {destination}")
            print((destination / "SHA256SUMS").read_text(encoding="ascii"), end="")
    except ImportError as error:
        parser.exit(1, f"{error}; install requirements-dev.txt for the artwork tests\n")
    except subprocess.CalledProcessError as error:
        return error.returncode
    except (OSError, ValueError, BadZipFile) as error:
        parser.exit(1, f"{error}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
