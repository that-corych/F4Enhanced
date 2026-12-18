"""Check the real release's named techniques and pass order; no rendering implied."""
import re
import unittest
from pathlib import Path
from tools.package import SHADER, PRESET

ROOT = Path(__file__).resolve().parents[1]
SUFFIX = "@Fallout4ScreenReflections.fx"


class EffectLayoutTests(unittest.TestCase):
    def setUp(self):
        self.fx = (ROOT / SHADER).read_text()
        self.ini = (ROOT / PRESET).read_text()

    def test_preset_keeps_grade_opt_in_and_ao_after_ssr(self):
        values = dict(re.findall(r"(?m)^(Techniques|TechniqueSorting)=(.+)$", self.ini))
        default = ["Fallout4ScreenReflections", "Fallout4ContactAO"]
        ordered = default + ["F4EnhancedWastelandColor"]
        self.assertEqual(values["Techniques"].split(","), [tech+SUFFIX for tech in default])
        self.assertEqual(values["TechniqueSorting"].split(","), [tech+SUFFIX for tech in ordered])
        self.assertEqual(re.findall(r"(?m)^technique\s+(\w+)", self.fx), ordered)

    def test_ao_and_grade_have_distinct_entry_points(self):
        stages = re.findall(r"PixelShader\s*=\s*(\w+)\s*;", self.fx)
        self.assertEqual(stages, ["F4SSR_Trace", "F4SSR_Composite", "F4AO_Trace",
                                  "F4AO_Composite", "F4GRADE_Composite"])

    def test_reconstructable_grade_bounds(self):
        # The contrast-only luminance curve preserves both SDR endpoints and stays
        # monotone over the allowed parameter range.
        for contrast in (-0.30, 0.0, 0.20, 0.45):
            out = [x + contrast*(x-0.5)*4*x*(1-x) for x in (n/256 for n in range(257))]
            self.assertEqual(out[0], 0.0)
            self.assertEqual(out[-1], 1.0)
            self.assertTrue(all(b >= a for a, b in zip(out, out[1:])))
