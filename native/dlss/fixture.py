#!/usr/bin/env python3
"""Generate a deterministic example trace with object motion, reset and resize."""
import json
from pathlib import Path
import sys

LUID = "0123456789abcdef"
IDENTITY = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]


def frame(i, render, output, *, reset=False, cut=False):
    a = {"type": "frame", "frame": i, "adapter_luid": LUID, "token": 2000 + i,
         "viewport": 0, "render": render, "output": output, "present": output[:],
         "options": {"mode": "DLAA" if render == output else "Quality", "auto_exposure": True},
         "pass_order": {"scene_color": 10, "temporal_seam": 20, "tonemap": 30, "hud": 40,
                        "present": 50, "vanilla_taa": "observed_reference"},
         "temporal": {"reset": reset, "cut": cut, "ui_transition": False, "depth_inverted": False,
                      "near": 0.1, "far": 6000, "dt_ms": 16.6667, "jitter_px": [0.25, -0.375],
                      "clip_from_view": IDENTITY[:], "view_from_clip": IDENTITY[:],
                      "previous_clip_from_current_clip": IDENTITY[:], "metadata_token": 2000 + i,
                      "metadata_viewport": 0},
         "buffers": {}}
    for role, fmt, stage in (
        ("color", "R16G16B16A16_FLOAT", "pre_taa_scene_color"),
        ("output", "R16G16B16A16_FLOAT", "upscale_output"),
        ("depth", "R32_FLOAT", "world_depth"),
        ("motion", "R16G16_FLOAT", "world_motion"),
    ):
        size = output if role == "output" else render
        d = {"dxgi_format": fmt, "dimension": "Texture2D", "samples": 1,
             "texture": size[:], "region": [0, 0] + size, "producer": stage,
             "resource_id": f"resource_{role}_{size[0]}_{size[1]}", "frame": i, "token": a["token"],
             "viewport": a["viewport"], "adapter_luid": LUID}
        if role in {"color", "output"}:
            d["encoding"] = "scene_linear_hdr"
        if role == "depth":
            d["inverted"] = False
        if role == "motion":
            d.update(units="render_pixels", direction="current_to_previous",
                     jittered=False, includes_camera=True,
                     scale_to_normalized=[1.0 / render[0], 1.0 / render[1]])
        a["buffers"][role] = d
    return a


def records():
    a = frame(0, [1280, 720], [1920, 1080], reset=True)
    b = frame(1, [1280, 720], [1920, 1080])
    b["motion_probe"] = {"scene": "stationary_camera_moving_object", "object_px": [-7.0, 2.0],
                         "background_px": [0, 0], "expected_object_px": [-7, 2]}
    c = frame(2, [1707, 960], [2560, 1440], reset=True)
    d = frame(3, [1707, 960], [2560, 1440], reset=True, cut=True)
    return [{"type": "capture", "schema": 1, "source": "synthetic", "game": "Fallout 4",
             "runtime": "1.11.240.0", "api": "D3D11", "exe_sha256": "0" * 64, "adapter_luid": LUID}, a, b, c, d]


if __name__ == "__main__":
    s = "".join(json.dumps(f, separators=(",", ":"), allow_nan=False) + "\n" for f in records())
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(s, encoding="utf-8")
    else:
        sys.stdout.write(s)
