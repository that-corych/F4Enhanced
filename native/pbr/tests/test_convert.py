import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image

spec = importlib.util.spec_from_file_location("pbr", Path(__file__).parents[1] / "convert.py")
pbr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pbr)


class ConverterTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.src = self.root / "source"
        self.src.mkdir()

    def img(self, path, color, size=(2, 1), mode="RGB"):
        path = self.src / path
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new(mode, size, color).save(path)
        return path

    def run_convert(self, layout="conservative", rules=None, out="out"):
        dest = self.root / out
        report = pbr.convert(self.src, dest, rules or {}, layout)
        return report["materials"][0], dest

    def map(self, r, dest, role="orm"):
        with Image.open(dest / r["outputs"][role]) as im:
            self.assertNotIn("srgb", im.info)
            self.assertNotIn("gamma", im.info)
            return list(im.get_flattened_data() if hasattr(im, "get_flattened_data") else im.getdata())

    def test_explicit_fo4_channels_and_source_untouched(self):
        src = self.img("DLC/road_s.png", (115, 253, 45))
        before = src.read_bytes()
        m, out = self.run_convert("fo4-specgloss")
        self.assertEqual(self.map(m, out), [(255, 2, 0)] * 2)
        self.assertEqual(self.map(m, out, "legacy_specular"), [115, 115])
        self.assertEqual(src.read_bytes(), before)

    def test_conservative_without_layout_and_unverified_roughness(self):
        self.img("wood_s.png", (255, 255, 255))
        m, out = self.run_convert()
        self.assertEqual(self.map(m, out), [(255, 166, 0)] * 2)
        self.assertIn("not confirmed", m["warnings"][0])
        self.assertNotIn("legacy_specular", m["outputs"])

    def test_roughness_and_metallic_overrides(self):
        self.img("wall_s.png", (255, 255, 0))
        m, out = self.run_convert("fo4-specgloss", {"wall": {"roughness": 0.4, "metallic": 0.8}})
        self.assertEqual(self.map(m, out), [(255, 102, 204)] * 2)

    def test_metallic_mask_not_guessed_or_resized(self):
        self.img("wall_s.png", (255, 255, 0))
        self.img("mask.png", (45, 99, 155), size=(3, 1))
        m, out = self.run_convert("fo4-specgloss", {"wall": {"metallic_mask": {"path": "mask.png", "channel": "B"}}})
        self.assertEqual(self.map(m, out), [(255, 0, 0)] * 2)
        self.assertTrue(any("size differs" in w for w in m["warnings"]))
        self.img("mask.png", (45, 99, 155))
        m, out = self.run_convert("fo4-specgloss", {"wall": {"metallic_mask": {"path": "mask.png", "channel": "B"}}}, "out2")
        self.assertEqual(self.map(m, out), [(255, 0, 155)] * 2)

    def test_bc5_two_channel_spec_gloss(self):
        path = self.src / "paint_s.dds"
        Image.new("RGB", (4, 4), (112, 33, 99)).save(path, pixel_format="BC5")
        m, out = self.run_convert("fo4-specgloss")
        self.assertEqual(self.map(m, out), [(255, 222, 0)] * 16)
        self.assertEqual(self.map(m, out, "legacy_specular"), [112] * 16)

    def test_dds_input(self):
        self.img("paint_s.dds", (112, 33, 99))
        m, out = self.run_convert("fo4-specgloss")
        self.assertEqual(self.map(m, out), [(255, 222, 0)] * 2)

    def test_ambiguous_suffix_is_reported_not_guessed(self):
        self.img("wood_s.png", (255, 255, 255))
        self.img("wood_s.dds", (0, 0, 0))
        m, out = self.run_convert("fo4-specgloss")
        self.assertNotIn("outputs", m)
        self.assertTrue((out / "manifest.json").is_file())
        self.assertIn("ambiguous", m["warnings"][0])

    def test_existing_or_nested_output_rejected(self):
        self.img("wall_n.png", (0, 0, 0))
        existing = self.root / "existing"
        existing.mkdir()
        (existing / "example").write_text("unchanged")
        for path in (existing, self.src / "generated"):
            with self.assertRaisesRegex(ValueError, "separate"):
                pbr.convert(self.src, path, {}, "conservative")
        self.assertEqual((existing / "example").read_text(), "unchanged")

    def test_casefold_paths_and_invalid_rules(self):
        rules = self.root / "rules.json"
        rules.write_text(json.dumps({"materials": {"Set/WALL": {"metallic": 0.8}}}))
        self.assertEqual(pbr.load_config(rules), {"set/wall": {"metallic": 0.8}})
        for key in ("../escape", "/absolute", "C:/file", "safe/CON", "a\\b"):
            rules.write_text(json.dumps({"materials": {key: {"metallic": 0.8}}}))
            with self.assertRaisesRegex(ValueError, "Unsafe"):
                pbr.load_config(rules)

    def test_order_and_files_are_deterministic(self):
        self.img("b_s.png", (22, 111, 226))
        self.img("sub/a_n.png", (0, 0, 0))
        pbr.convert(self.src, self.root / "first", {}, "fo4-specgloss")
        pbr.convert(self.src, self.root / "second", {}, "fo4-specgloss")
        first, second = self.root / "first", self.root / "second"
        for path in first.rglob("*"):
            if path.is_file():
                self.assertEqual(path.read_bytes(), (second / path.relative_to(first)).read_bytes())


if __name__ == "__main__":
    unittest.main()
