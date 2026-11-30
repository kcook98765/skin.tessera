#!/usr/bin/env python3
"""Validate the standalone skin and check its Kodi ZIP and Git source archive."""

import argparse
import io
import re
import subprocess
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
ADDON_ID = "skin.tessera"
COMPANION_ID = "script.tessera.layout"
RUNTIME_DIRS = {"colors", "extras", "fonts", "language", "media", "playlists", "resources", "themes", "xml"}
REQUIRED = {
    "addon.xml", "LICENSE", "NOTICE.md", "colors/defaults.xml",
    "xml/Defaults.xml", "xml/Font.xml", "xml/Home.xml", "xml/Includes.xml", "xml/SkinSettings.xml", "xml/Startup.xml",
    "language/resource.language.en_gb/strings.po",
    "fonts/NotoMono-Regular.ttf", "fonts/NotoSans-Regular.ttf", "fonts/Roboto-Thin.ttf",
    "fonts/heebo_licence.txt", "fonts/mardoto_license.txt", "fonts/noto_license.txt", "fonts/roboto_license.txt",
    "extras/home-images/LICENSE", "media/windows/subtitles/flags/LICENSE.txt",
    "media/colors/white.png", "media/buttons/button-fo.png", "media/buttons/button-nofo.png",
    "media/dialogs/dialog-bg.png", "media/spinner.png", "resources/splash.png",
}
ASSET_TAGS = {"icon", "fanart", "screenshot", "banner", "clearlogo"}
SOURCE_EXCLUDED = {
    ".gitattributes", ".github", ".gitignore", "AGENTS.md", "requirements-dev.txt", "tests", "tools",
    "docs/ARCHITECTURE.md", "docs/DEVELOPMENT.md", "docs/PHYSICAL-DEVICE-CHECKLIST.md",
    "docs/brand/README.md",
}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def names(output):
    return set(output.decode("utf-8").split("\0")) - {""}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def runtime(name):
    return name in {"addon.xml", "LICENSE", "NOTICE.md"} or name.partition("/")[0] in RUNTIME_DIRS


def read_skin():
    files = {}
    tracked = names(git("ls-files", "--cached", "-z"))
    require(not any(name.split("/", 1)[0] in {ADDON_ID, COMPANION_ID} for name in tracked),
            "Expected the skin at the repository root without nested add-ons")
    for name in sorted(filter(runtime, tracked)):
        path = ROOT / name
        require(not any(part in {"", ".", ".."} for part in name.split("/"))
                and not any(c in "\\:" or ord(c) < 32 for c in name), f"Unsafe ZIP path: {name!r}")
        require(path.is_file() and path.resolve() == path, f"Expected a regular skin file: {name}")
        files[name] = path.read_bytes()
    return files


def validate_skin(files):
    missing = {name for name in REQUIRED if not files.get(name)}
    require(not missing, f"Missing or empty skin files: {', '.join(sorted(missing))}")
    xml = {}
    for name, content in files.items():
        if name.endswith((".xml", ".xsp")):
            try:
                xml[name] = ET.fromstring(content)
            except ET.ParseError as error:
                raise ValueError(f"{name}: {error}") from error

    manifest = xml["addon.xml"]
    require(manifest.tag == "addon" and manifest.get("id") == ADDON_ID,
            f"addon.xml: expected <addon> with ID {ADDON_ID}")
    version = manifest.get("version", "")
    require(re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version), "addon.xml: expected major.minor.patch")
    for addon, minimum in (("xbmc.gui", "5.17.0"), (COMPANION_ID, version)):
        imports = manifest.findall(f"requires/import[@addon='{addon}']")
        require(len(imports) == 1 and imports[0].get("version") == minimum
                and imports[0].get("optional", "false") == "false",
                f"addon.xml: expected one required {addon} import at {minimum}")
    require(manifest.find("extension[@point='xbmc.gui.skin']/res[@default='true'][@folder='xml']") is not None,
            "addon.xml: expected the default skin resolution to use xml/")

    assets = manifest.findall("extension[@point='xbmc.addon.metadata']/assets")
    require(len(assets) == 1, "addon.xml: expected one metadata assets section")
    for tag, low, high in (("icon", 1, 1), ("fanart", 1, 1), ("screenshot", 1, 10)):
        require(low <= len(assets[0].findall(tag)) <= high, f"addon.xml: invalid {tag} count")
    for asset in assets[0]:
        name = (asset.text or "").strip()
        require(asset.tag in ASSET_TAGS and not len(asset) and files.get(name),
                f"addon.xml: invalid or missing {asset.tag} asset: {name!r}")

    print(f"Validated {ADDON_ID} {version}: {len(xml)} XML files, manifest media and required skin files.")
    return version


def check_members(data, wrapper, expected):
    prefix = wrapper + "/"
    expected_files = {prefix + name for name in expected}
    expected_dirs = {prefix + str(parent) + "/" for name in expected
                     for parent in Path(name).parents if parent != Path(".")}
    expected_dirs.add(prefix)
    with ZipFile(io.BytesIO(data)) as archive:
        entries = archive.namelist()
        require(len(set(entries)) == len(entries), f"{wrapper}: duplicate ZIP entries")
        actual_files = {name for name in entries if not name.endswith("/")}
        unexpected = set(entries) - expected_files - expected_dirs
        missing = expected_files - actual_files
        require(not unexpected and not missing,
                f"{wrapper}: missing {sorted(missing)}, unexpected {sorted(unexpected)}")
        corrupt = archive.testzip()
        require(corrupt is None, f"{wrapper}: corrupt ZIP entry: {corrupt}")


def wrapped_zip(files):
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as archive:
        for name, data in sorted(files.items()):
            entry = ZipInfo(f"{ADDON_ID}/{name}")  # fixed DOS epoch timestamp
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    return buffer.getvalue()


def check_source_archive(revision):
    wrapper = f"{ADDON_ID}-main"
    tree = git("rev-parse", "--verify", "--end-of-options", f"{revision}^{{tree}}").decode().strip()
    source = names(git("ls-tree", "-rz", "--name-only", tree))
    expected = {name for name in source
                if not any(name == path or name.startswith(path + "/") for path in SOURCE_EXCLUDED)}
    require(REQUIRED <= expected, "Git source archive is missing required skin files")
    require({"README.md", "docs/brand/GALLERY.md", "docs/brand/tessera.svg"} <= expected,
            "Git source archive is missing the README, gallery attribution or editable brand artwork")
    data = git("archive", "--format=zip", f"--prefix={wrapper}/", tree)
    check_members(data, wrapper, expected)
    print(f"Verified Git source archive ({wrapper}/): runtime, user docs and legal files present; development files excluded.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-archive", metavar="REV", help="also check Git archive export rules at REV")
    parser.add_argument("--output-dir", type=Path, help="keep a versioned install ZIP in this directory")
    args = parser.parse_args()
    try:
        files = read_skin()
        version = validate_skin(files)
        package = wrapped_zip(files)
        check_members(package, ADDON_ID, files)
        require(package == wrapped_zip(files), "Repeated install ZIP builds differ")
        print(f"Verified deterministic {ADDON_ID}/ install ZIP ({len(files)} files).")
        if args.source_archive:
            check_source_archive(args.source_archive)
        if args.output_dir:
            args.output_dir.mkdir(parents=True, exist_ok=True)
            output = args.output_dir / f"{ADDON_ID}-{version}.zip"
            with output.open("xb") as stream:
                stream.write(package)
            print(f"Wrote {output}")
    except (BadZipFile, OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
