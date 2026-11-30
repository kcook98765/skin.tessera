"""Contracts for Tessera's shipped add-on and startup artwork."""

from pathlib import Path
import unittest
from xml.etree.ElementTree import parse

ROOT = Path(__file__).resolve().parents[1]
ADDONS = ("skin.tessera", "script.tessera.layout")
TAGLINE = "Your media, your mosaic"


class BrandTests(unittest.TestCase):
    def test_manifests_pair_versions_and_reference_brand_assets(self):
        skin, companion = (parse(ROOT / addon / "addon.xml").getroot() for addon in ADDONS)
        pair = skin.find("requires/import[@addon='script.tessera.layout']")
        self.assertEqual(skin.get("version"), companion.get("version"))
        self.assertEqual(pair.get("version"), companion.get("version"))
        for manifest in (skin, companion):
            with self.subTest(addon=manifest.get("id")):
                metadata = manifest.find("extension[@point='xbmc.addon.metadata']")
                self.assertEqual(metadata.findtext("description[@lang='en_GB']").splitlines()[0], TAGLINE)
                self.assertEqual(metadata.findtext("assets/icon"), "resources/branding/icon.png")
                self.assertEqual(metadata.findtext("assets/fanart"), "resources/fanart.jpg")
                self.assertFalse((ROOT / manifest.get("id") / "resources/icon.png").exists())

    def test_shipped_images_decode_in_expected_format_size_and_color_mode(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow is required to validate development artwork")

        assets = [("skin.tessera/resources/splash.png", "PNG", (1920, 1080))]
        for addon in ADDONS:
            assets.extend(((f"{addon}/resources/branding/icon.png", "PNG", (512, 512)),
                           (f"{addon}/resources/fanart.jpg", "JPEG", (1920, 1080))))
        for path, format_, size in assets:
            with self.subTest(path=path), Image.open(ROOT / path) as image:
                self.assertEqual((image.format, image.size, image.mode), (format_, size, "RGB"))
                self.assertNotIn("transparency", image.info)
                image.load()

    def test_editable_source_uses_exact_tagline(self):
        art = parse(ROOT / "docs/brand/tessera.svg").getroot()
        self.assertEqual(art.findtext(".//*[@id='tagline']"), TAGLINE)
