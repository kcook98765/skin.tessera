import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree.ElementTree import fromstring
from zipfile import ZipFile

from tools import package


class ScreenshotPackageTests(unittest.TestCase):
    def test_ordered_jpeg_galleries_are_packaged_unchanged(self):
        from PIL import Image

        with TemporaryDirectory(dir=package.ROOT) as temporary:
            destination = package.build(package.ROOT, Path(temporary))
            version = destination.name.removeprefix("tessera-")
            for addon_id in package.ADDONS:
                source = package.ROOT / addon_id
                filename = f"{addon_id}-{version}.zip"
                with self.subTest(addon=addon_id), ZipFile(destination / filename) as archive:
                    manifest = fromstring(archive.read(f"{addon_id}/addon.xml"))
                    paths = [node.text for node in manifest.findall(
                        "extension[@point='xbmc.addon.metadata']/assets/screenshot")]
                    self.assertTrue(1 <= len(paths) <= 10, paths)
                    gallery = "resources/screenshots"
                    expected = sorted(path.relative_to(source).as_posix()
                                      for path in (source / gallery).glob("*.jpg"))
                    self.assertEqual(paths, expected)
                    self.assertEqual(sorted(name for name in archive.namelist()
                                            if name.startswith(f"{addon_id}/{gallery}/")),
                                     [f"{addon_id}/{path}" for path in paths])
                    for path in paths:
                        with self.subTest(path=path), Image.open(source / path) as image:
                            self.assertEqual((image.format, image.size), ("JPEG", (1280, 720)))
                            image.load()
                            self.assertEqual(archive.read(f"{addon_id}/{path}"),
                                             (source / path).read_bytes())


class PackageTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for addon_id, required in package.REQUIRED.items():
            for name in required - {"addon.xml"}:
                path = self.root / addon_id / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"fixture")
        self.write_manifest(package.COMPANION)
        self.write_manifest(package.SKIN, requires=self.dependency())

    def dependency(self, version="1.2.3", extra=""):
        return f'<requires><import addon="{package.COMPANION}" version="{version}" {extra}/></requires>'

    def write_manifest(self, addon_id, *, manifest_id=None, version="1.2.3", requires="", assets=None):
        metadata = '<extension point="xbmc.addon.metadata">'
        if assets is not None:
            metadata += f"<assets>{assets}</assets>"
        manifest = f'<addon id="{manifest_id or addon_id}" version="{version}">{requires}{metadata}</extension></addon>'
        (self.root / addon_id / "addon.xml").write_text(manifest, encoding="utf-8")

    def test_rejects_bad_manifest_id_version_and_xml(self):
        self.write_manifest(package.COMPANION, manifest_id="script.other")
        with self.assertRaisesRegex(ValueError, "expected <addon> with ID"):
            package.validate_sources(self.root)
        self.write_manifest(package.COMPANION, version="1.2.4")
        with self.assertRaisesRegex(ValueError, "manifest versions must match"):
            package.validate_sources(self.root)
        (self.root / package.COMPANION / "addon.xml").write_text("<addon>", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, r"script\.tessera\.layout/addon\.xml:"):
            package.validate_sources(self.root)

    def test_rejects_missing_wrong_or_optional_companion_dependency(self):
        for requires in ("", self.dependency("1.2.2"), self.dependency(extra='optional="true"')):
            with self.subTest(requires=requires):
                self.write_manifest(package.SKIN, requires=requires)
                with self.assertRaisesRegex(ValueError, "expected one required .* dependency"):
                    package.validate_sources(self.root)

    def test_accepts_no_artwork_and_packages_supported_declared_artwork(self):
        package.validate_sources(self.root)
        names = ("resources/icon.png", "resources/fanart.jpg", "resources/screenshot.png", "resources/second.png")
        for name in names:
            (self.root / package.COMPANION / name).write_bytes(b"image fixture")
        assets = "".join(f"<{tag}>{name}</{tag}>" for tag, name in
                         zip(("icon", "fanart", "screenshot", "screenshot"), names))
        self.write_manifest(package.COMPANION, assets=assets)
        destination = package.build(self.root, self.root / "dist")
        with ZipFile(destination / f"{package.COMPANION}-1.2.3.zip") as archive:
            for name in names:
                self.assertIn(f"{package.COMPANION}/{name}", archive.namelist())

    def test_rejects_missing_unsafe_or_unsupported_asset_references(self):
        for asset, message in (
            ("<icon>resources/missing.png</icon>", "missing metadata asset"),
            ("<screenshot>resources/../icon.png</screenshot>", "Unsafe package path"),
            ("<fanart>https://example.invalid/image.jpg</fanart>", "Unsafe package path"),
            ("<icon>/resources/icon.png</icon>", "Unsafe package path"),
            (r"<icon>resources\icon.png</icon>", "Unsafe package path"),
            ("<icon/>", "Unsafe package path"),
            ("<thumbnail>resources/icon.png</thumbnail>", "unsupported metadata asset"),
        ):
            with self.subTest(asset=asset):
                self.write_manifest(package.COMPANION, assets=asset)
                with self.assertRaisesRegex(ValueError, message):
                    package.validate_sources(self.root)

    def test_rejects_missing_required_file_before_writing_output(self):
        (self.root / package.SKIN / "xml/Home.xml").unlink()
        destination = self.root / "dist"
        with self.assertRaisesRegex(ValueError, "missing required files: xml/Home.xml"):
            package.build(self.root, destination)
        self.assertFalse(destination.exists())

    def test_rejects_zip_with_wrong_root_or_traversal(self):
        output = self.root / "wrong.zip"
        for path, message in (("addon.xml", "ZIP entries do not match"),
                              (f"{package.SKIN}/../addon.xml", "Unsafe package path")):
            with self.subTest(path=path):
                with ZipFile(output, "w") as archive:
                    archive.writestr(path, b"fixture")
                with self.assertRaisesRegex(ValueError, message):
                    package.validate_archive(output, package.SKIN, {"addon.xml"})

    def test_preserves_existing_build_and_detects_checksum_mismatch(self):
        output = self.root / "dist"
        destination = package.build(self.root, output)
        names = [f"{addon_id}-1.2.3.zip" for addon_id in package.ADDONS]
        original = {path.name: path.read_bytes() for path in destination.iterdir()}
        self.write_manifest(package.COMPANION, assets="")
        with self.assertRaisesRegex(ValueError, "Output already exists"):
            package.build(self.root, output)
        self.assertEqual(original, {path.name: path.read_bytes() for path in destination.iterdir()})
        (destination / names[0]).write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "SHA256SUMS mismatch"):
            package.verify_checksums(destination, names)
