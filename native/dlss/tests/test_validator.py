import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from fixture import records
from validate_trace import validate, load_jsonl


class ContractTest(unittest.TestCase):
    def assert_rejects(self, blobs, needle):
        self.assertTrue(any(needle in s for s in validate(blobs, require_probes=True)),
                        msg=validate(blobs, require_probes=True))

    def test_nominal_fixture(self):
        self.assertEqual(validate(records(), require_probes=True), [])

    def test_resize_without_reset(self):
        q = records()
        q[3]["temporal"]["reset"] = False
        self.assert_rejects(q, "resize requires")

    def test_camera_cut_without_reset(self):
        q = records()
        q[4]["temporal"]["reset"] = False
        self.assert_rejects(q, "transition must reset")

    def test_stale_depth(self):
        q = records()
        q[2]["buffers"]["depth"]["token"] = q[1]["token"]
        self.assert_rejects(q, "stale or mis-tagged")

    def test_hud_before_upscale(self):
        q = records()
        q[1]["pass_order"]["hud"] = 15
        self.assert_rejects(q, "recorded pass order")

    def test_no_per_object_motion(self):
        q = records()
        q[2]["motion_probe"]["object_px"] = [0, 0]
        self.assert_rejects(q, "independently of camera")

    def test_motion_sign(self):
        q = records()
        q[2]["motion_probe"]["object_px"] = [7, -2]
        self.assert_rejects(q, "magnitude or sign")

    def test_resized_frame_lifetime(self):
        q = records()
        q[3]["buffers"]["motion"]["region"] = [0, 0, 1280, 720]
        self.assert_rejects(q, "tag extent")

    def test_color_stage_and_resource_alias(self):
        q = records()
        q[1]["buffers"]["color"]["producer"] = "present"
        q[1]["buffers"]["output"]["resource_id"] = q[1]["buffers"]["color"]["resource_id"]
        problems = validate(q)
        self.assertTrue(any("wrong producer stage" in s for s in problems))
        self.assertTrue(any("aliases" in s for s in problems))

    def test_singular_projection_rejected(self):
        q = records()
        q[1]["temporal"]["view_from_clip"] = [0] * 16
        self.assert_rejects(q, "singular")

    def test_inconsistent_inverse_rejected(self):
        q = records()
        q[1]["temporal"]["view_from_clip"][0] = 2
        self.assert_rejects(q, "inconsistent inverse")

    def test_unverified_source_is_not_game_evidence(self):
        problems = validate(records(), expected_hash="0" * 64)
        self.assertTrue(any("synthetic trace cannot attest" in s for s in problems))

    def test_exposure_requires_texture_when_disabled(self):
        q = records()
        q[1]["options"]["auto_exposure"] = False
        self.assert_rejects(q, "missing exposure buffer")

    def test_shader_resolution_and_motion_scale(self):
        q = records()
        q[3]["buffers"]["motion"]["scale_to_normalized"] = [1 / 1280, 1 / 720]
        self.assert_rejects(q, "does not convert current render pixels")

    def test_invalid_nonfinite_json(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "trace.jsonl"
            p.write_text('{"bad": NaN}\n')
            with self.assertRaises(ValueError):
                load_jsonl(p)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "trace.jsonl"
            p.write_text("".join(json.dumps(x) + "\n" for x in records()))
            script = Path(__file__).resolve().parents[1] / "validate_trace.py"
            valid = subprocess.run([sys.executable, str(script), "--require-probes", str(p)], capture_output=True, text=True)
            self.assertEqual(valid.returncode, 0, valid.stderr)
            q = records()
            q[3]["temporal"]["reset"] = False
            p.write_text("".join(json.dumps(x) + "\n" for x in q))
            invalid = subprocess.run([sys.executable, str(script), "--require-probes", str(p)], capture_output=True, text=True)
            self.assertEqual(invalid.returncode, 1, invalid.stdout)
            self.assertIn("resize requires history reset", invalid.stderr)


if __name__ == "__main__":
    unittest.main()
