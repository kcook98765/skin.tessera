#!/usr/bin/env python3
"""Build deterministic install-from-ZIP archives with one add-on at each root."""

from hashlib import file_digest
from pathlib import Path
from xml.etree.ElementTree import parse
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
ADDONS = ("script.tessera.layout", "skin.tessera")
EXCLUDED = {"__pycache__", ".pytest_cache"}


def archive(addon_id, destination):
    source = ROOT / addon_id
    manifest = parse(source / "addon.xml").getroot()
    if manifest.get("id") != addon_id:
        raise ValueError(f"Manifest ID differs from source directory: {source}")
    version = manifest.attrib["version"]
    output = destination / f"{addon_id}-{version}.zip"
    with ZipFile(output, "w") as package:
        for path in sorted(source.rglob("*")):
            if path.is_symlink():
                raise ValueError(f"Unexpected symlink: {path}")
            if not path.is_file() or path.suffix in {".pyc", ".pyo"}:
                continue
            relative = path.relative_to(source)
            if EXCLUDED.intersection(relative.parts):
                continue
            entry = ZipInfo((Path(addon_id) / relative).as_posix(), (2026, 11, 29, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            package.writestr(entry, path.read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(output) as package:
        corrupt = package.testzip()
        if corrupt:
            raise ValueError(f"Corrupt archive entry: {corrupt}")
    with output.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    return output, digest


def main():
    version = parse(ROOT / "skin.tessera" / "addon.xml").getroot().attrib["version"]
    destination = ROOT / "dist" / f"tessera-{version}"
    destination.mkdir(parents=True, exist_ok=True)
    checksums = []
    for addon_id in ADDONS:
        output, digest = archive(addon_id, destination)
        checksums.append(f"{digest}  {output.name}")
    (destination / "SHA256SUMS").write_text("\n".join(checksums) + "\n", encoding="ascii")
    print("\n".join(checksums))


if __name__ == "__main__":
    main()
