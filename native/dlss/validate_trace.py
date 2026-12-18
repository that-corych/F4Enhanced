#!/usr/bin/env python3
"""Offline validator for an opt-in Fallout 4 D3D11 DLSS-SR capture trace."""
import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path

FORMATS = {
    "color": {"R16G16B16A16_FLOAT", "R11G11B10_FLOAT", "R32G32B32A32_FLOAT"},
    "output": {"R16G16B16A16_FLOAT", "R11G11B10_FLOAT", "R32G32B32A32_FLOAT"},
    "depth": {"R32_FLOAT", "D32_FLOAT", "D24_UNORM_S8_UINT", "R24_UNORM_X8_TYPELESS", "D32_FLOAT_S8X24_UINT", "R32_FLOAT_X8X24_TYPELESS", "R16_UNORM", "D16_UNORM"},
    "motion": {"R16G16_FLOAT", "R32G32_FLOAT"},
    "exposure": {"R16_FLOAT", "R32_FLOAT"},
}
RESET_BOOLEANS = ("reset", "cut", "ui_transition")
SHA256 = re.compile(r"[0-9a-fA-F]{64}\Z")
LUID = re.compile(r"[0-9a-fA-F]{16}\Z")
ROLE_STAGES = {"color": "pre_taa_scene_color", "output": "upscale_output", "depth": "world_depth", "motion": "world_motion", "exposure": "scene_exposure"}


def numeric(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return False
    try:
        return math.isfinite(v)
    except OverflowError:
        return False


def positive_int(v):
    return not isinstance(v, bool) and isinstance(v, int) and v > 0


def integer(v):
    return not isinstance(v, bool) and isinstance(v, int) and v >= 0


def vector(v, n):
    return isinstance(v, list) and len(v) == n and all(numeric(x) for x in v)


def extent(v, max_side=16384):
    return isinstance(v, list) and len(v) == 2 and all(positive_int(x) and x <= max_side for x in v)


def nonsingular(v):
    """Check finite 4x4 projection transform scaled per row for conditioning."""
    if not vector(v, 16):
        return False
    rows = [v[i:i + 4] for i in range(0, 16, 4)]
    for i, row in enumerate(rows):
        scale = max(abs(x) for x in row)
        if not scale:
            return False
        rows[i] = [x / scale for x in row]
    for j in range(4):
        k = max(range(j, 4), key=lambda x: abs(rows[x][j]))
        if abs(rows[k][j]) < 1e-10:
            return False
        rows[j], rows[k] = rows[k], rows[j]
        for k in range(j + 1, 4):
            q = rows[k][j] / rows[j][j]
            rows[k] = [a - q * b for a, b in zip(rows[k], rows[j])]
    return True


def close(v, goal, tol=1e-6):
    return vector(v, len(goal)) and all(math.isclose(x, y, rel_tol=tol, abs_tol=tol) for x, y in zip(v, goal))


def inverse_pair(a, b):
    if not nonsingular(a) or not nonsingular(b):
        return False
    for i in range(4):
        for j in range(4):
            value = sum(a[4 * i + k] * b[4 * k + j] for k in range(4))
            if not math.isclose(value, float(i == j), rel_tol=1e-4, abs_tol=1e-4):
                return False
    return True


def validate(records, expected_hash=None, require_probes=False):
    """Return list of human-readable problems; empty means contract checks pass."""
    errors = []
    first = records[0] if records else {}
    meta = first if isinstance(first, dict) else {}
    if meta.get("type") != "capture" or type(meta.get("schema")) is not int or meta["schema"] != 1:
        errors.append("line 1: expected capture metadata (schema 1)")
    if meta.get("game") != "Fallout 4" or meta.get("runtime") != "1.11.240.0" or meta.get("api") != "D3D11":
        errors.append("line 1: target must be Fallout 4 1.11.240.0 on D3D11")
    sha = meta.get("exe_sha256")
    if not isinstance(sha, str) or not SHA256.fullmatch(sha):
        errors.append("line 1: missing executable SHA-256")
    elif expected_hash and sha.lower() != expected_hash.lower():
        errors.append("line 1: executable SHA-256 does not match the independently supplied game binary")
    adapter = meta.get("adapter_luid")
    if not isinstance(adapter, str) or not LUID.fullmatch(adapter):
        errors.append("line 1: adapter_luid must be 16 hex digits")
    is_synth = meta.get("source") == "synthetic"
    if meta.get("source") not in ("synthetic", "game"):
        errors.append("line 1: source must be synthetic or game")
    if expected_hash and is_synth:
        errors.append("line 1: a synthetic trace cannot attest to the game executable")
    if len(records) < 2:
        errors.append("no frame records")
    previous = None
    seen_moving_probe = False
    seen_resize = False
    for line, f in enumerate(records[1:], 2):
        def demand(condition, message):
            if not condition:
                errors.append(f"line {line}: {message}")
        if not isinstance(f, dict) or f.get("type") != "frame":
            demand(False, "expected frame object")
            continue
        index = f.get("frame")
        demand(integer(index), "invalid frame index")
        render, output, present = (f.get(k) for k in ("render", "output", "present"))
        have_dims = all(extent(x) for x in (render, output, present))
        demand(have_dims, "invalid render/output/present extent")
        if have_dims:
            demand(all(a <= b for a, b in zip(render, output)), "render extent exceeds output extent")
            demand(output == present, "output/present viewport mismatch")
        options = f.get("options")
        if not isinstance(options, dict):
            options = {}
        demand(options.get("mode") in ("DLAA", "Quality"), "unexpected mode for this spike")
        if have_dims:
            if options.get("mode") == "DLAA":
                demand(render == output, "DLAA requires native render and output extents")
            elif options.get("mode") == "Quality":
                demand(render[0] < output[0] and render[1] < output[1], "Quality SR expects subnative render extent")
        demand(isinstance(options.get("auto_exposure"), bool), "auto_exposure mode must be explicit")
        demand(f.get("adapter_luid") == adapter, "frame adapter differs from capture adapter")
        token, viewport = f.get("token"), f.get("viewport")
        demand(integer(token) and integer(viewport), "invalid feature token or viewport")

        t = f.get("temporal")
        if not isinstance(t, dict):
            t = {}
        for key in RESET_BOOLEANS:
            demand(isinstance(t.get(key), bool), f"temporal.{key} must be a boolean")
        demand(vector(t.get("jitter_px"), 2), "missing finite jitter in render pixels")
        demand(inverse_pair(t.get("clip_from_view"), t.get("view_from_clip")), "missing, singular, or inconsistent inverse projection transform")
        demand(nonsingular(t.get("previous_clip_from_current_clip")), "missing or singular previous-frame clip transform")
        n, far, delta = (t.get(k) for k in ("near", "far", "dt_ms"))
        demand(numeric(n) and numeric(far) and 0 < n < far, "invalid or absent projection planes")
        demand(numeric(delta) and 0 < delta <= 10000, "invalid or absent frame delta in milliseconds")
        demand(isinstance(t.get("depth_inverted"), bool), "depth convention must be explicit")
        demand(t.get("metadata_token") == token and t.get("metadata_viewport") == viewport, "temporal token/viewport does not match frame")

        reset = t.get("reset") is True
        if previous is None:
            demand(reset, "first frame needs history reset")
        if t.get("cut") or t.get("ui_transition"):
            demand(reset, "camera or interface transition must reset history")
        if previous is not None:
            prev_index, prev_token, prev_viewport, p_render, p_output, p_present, p_mode = previous
            if integer(index) and integer(prev_index):
                demand(index > prev_index, "frame index did not move forward")
                if index > prev_index + 1:
                    demand(reset, "discontinuous frame sequence requires history reset")
            if integer(token) and integer(prev_token):
                demand(token != prev_token, "feature frame token was reused")
            if viewport != prev_viewport or options.get("mode") != p_mode:
                demand(reset, "viewport or mode change requires history reset")
            if have_dims and all(extent(x) for x in (p_render, p_output, p_present)) and (render, output, present) != (p_render, p_output, p_present):
                seen_resize = True
                demand(reset, "resize requires history reset")
        previous = (index, token, viewport, render, output, present, options.get("mode"))

        order = f.get("pass_order")
        if not isinstance(order, dict):
            order = {}
        keys = ("scene_color", "temporal_seam", "tonemap", "hud", "present")
        positions = [order.get(k) for k in keys]
        demand(
            all(integer(x) for x in positions) and all(a < b for a, b in zip(positions, positions[1:])),
            "recorded pass order must be scene color < temporal seam < tonemap < HUD < present",
        )
        demand(order.get("vanilla_taa") in ("observed_reference", "bypassed_only_after_activation"),
               "recorded pre-TAA seam evidence or guarded TAA bypass is required")

        buffers = f.get("buffers")
        if not isinstance(buffers, dict):
            buffers = {}
        required = ("color", "depth", "motion", "output") + (() if options.get("auto_exposure") is True else ("exposure",))
        seen_ids = set()
        for role in required:
            res = buffers.get(role)
            if not isinstance(res, dict):
                demand(False, f"missing {role} buffer")
                continue
            demand(res.get("dimension") == "Texture2D", f"{role} must be Texture2D")
            fmt = res.get("dxgi_format")
            demand(isinstance(fmt, str) and fmt in FORMATS[role], f"{role} has invalid DXGI view format")
            demand(type(res.get("samples")) is int and res.get("samples") == 1, f"{role} must be single-sample")
            demand(res.get("frame") == index and res.get("token") == token and res.get("viewport") == viewport, f"{role} descriptor stale or mis-tagged")
            demand(res.get("adapter_luid") == adapter, f"{role} descriptor on wrong adapter")
            rid = res.get("resource_id")
            if isinstance(rid, str) and rid:
                demand(rid not in seen_ids, f"{role} resource aliases another DLSS resource")
                seen_ids.add(rid)
            else:
                demand(False, f"{role} missing stable resource ID")
            demand(res.get("producer") == ROLE_STAGES[role], f"{role} wrong producer stage")
            dims = output if role == "output" else ([1, 1] if role == "exposure" else render)
            tex, region = res.get("texture"), res.get("region")
            region_valid = (
                extent(tex) and isinstance(region, list) and len(region) == 4 and
                all(integer(v) for v in region) and positive_int(region[2]) and positive_int(region[3])
            )
            demand(bool(region_valid), f"{role} has invalid backing texture or subrect")
            if region_valid:
                demand(region[2:] == dims and region[0] + region[2] <= tex[0] and region[1] + region[3] <= tex[1],
                       f"{role} tag extent does not match target and backing texture")
                if role in ("color", "depth", "motion"):
                    color = buffers.get("color")
                    if isinstance(color, dict):
                        demand(region == color.get("region"), f"{role} does not align with scene color region")
            if role in ("color", "output"):
                demand(res.get("encoding") == "scene_linear_hdr", f"{role} is not traced as scene-linear HDR")
            elif role == "depth":
                demand(res.get("inverted") == t.get("depth_inverted"), "depth convention differs from temporal metadata")
            elif role == "motion":
                demand(res.get("units") == "render_pixels" and res.get("direction") == "current_to_previous",
                       "motion-vector units/direction do not match narrow spike contract")
                demand(res.get("jittered") is False and res.get("includes_camera") is True,
                       "motion must include camera motion but exclude projection jitter")
                if have_dims:
                    demand(close(res.get("scale_to_normalized"), [1.0 / render[0], 1.0 / render[1]]),
                           "motion scale does not convert current render pixels to normalized coordinates")

        probe = f.get("motion_probe")
        if probe is not None:
            if not isinstance(probe, dict):
                demand(False, "motion_probe must be an object")
                continue
            if probe.get("scene") == "stationary_camera_moving_object":
                moving, background = probe.get("object_px"), probe.get("background_px")
                defined = vector(moving, 2) and vector(background, 2)
                demand(defined, "moving-object probe has invalid samples")
                if defined:
                    noncamera = math.hypot(*moving) > 0.25 and math.hypot(*background) < 0.1
                    demand(noncamera, "motion probe does not show object movement independently of camera")
                    seen_moving_probe |= noncamera
                if "expected_object_px" in probe:
                    e = probe.get("expected_object_px")
                    demand(vector(e, 2) and close(moving, e, 1e-4), "object motion magnitude or sign differs from the reference")
    if require_probes:
        if not seen_moving_probe:
            errors.append("acceptance requires valid stationary-camera moving-object probe")
        if not seen_resize:
            errors.append("acceptance requires verified resize")
    return errors


def reject_nonfinite(s):
    raise ValueError(f"non-standard JSON number {s}")


def load_jsonl(path):
    records = []
    with path.open("r", encoding="utf-8") as file:
        for i, line in enumerate(file, 1):
            if not line.strip():
                raise ValueError(f"line {i}: empty record")
            if len(line) > 1024 * 1024:
                raise ValueError(f"line {i}: oversized record")
            if i > 10000:
                raise ValueError("too many records")
            try:
                records.append(json.loads(line, parse_constant=reject_nonfinite))
            except ValueError as exc:
                raise ValueError(f"line {i}: {exc}") from exc
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path, help="schema-1 JSON-lines capture")
    parser.add_argument("--game-exe", type=Path, help="cross-check metadata against this Fallout4.exe SHA-256")
    parser.add_argument("--require-probes", action="store_true", help="require valid moving object and resized-frame evidence")
    args = parser.parse_args()
    try:
        records = load_jsonl(args.trace)
        known_hash = None
        if args.game_exe:
            with args.game_exe.open("rb") as f:
                known_hash = hashlib.file_digest(f, "sha256").hexdigest()
        errors = validate(records, known_hash, args.require_probes)
    except (OSError, ValueError, TypeError, OverflowError) as error:
        print(f"INVALID TRACE: {error}", file=sys.stderr)
        return 2
    if errors:
        print(f"FAIL ({len(errors)} contract issues)", file=sys.stderr)
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"PASS: {len(records) - 1} {records[0]['source']} frame records satisfy the descriptor contract.")
    print("This does not prove DLSS feature activation, rendering quality, or game compatibility.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
