#!/usr/bin/env python3
"""Convert explicitly selected spec/gloss channels to loose PBR texture data."""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import tempfile

from PIL import Image


MAX_PIXELS = 16_777_216
CHANNELS = frozenset("RGBA")
EXTENSIONS = {".png", ".dds"}
RULE_KEYS = {"smoothness_channel", "specular_channel", "roughness", "metallic", "metallic_mask"}
TYPES = {"d": "base_color", "n": "normal", "s": "spec_gloss"}


def safe_relative(value):
    """Portable relative POSIX path, no drives, ADS, path traversal, or devices."""
    if not isinstance(value, str) or not value:
        raise ValueError("Material IDs and mask paths must be nonempty strings")
    parts = value.split("/")
    for p in parts:
        if (p in {"", ".", ".."} or p.endswith((" ", "."))
                or re.search(r'[<>:"\\|?*\x00-\x1f]', p)
                or re.fullmatch(r"(?i)(con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])", p.split(".")[0])):
            raise ValueError(f"Unsafe relative path: {value!r}")
    return PurePosixPath(*parts)


def alias(value):
    return str(safe_relative(value)).casefold()


def bounded(value, field):
    if (type(value) not in (int, float) or not math.isfinite(value)
            or not 0 <= value <= 1):
        raise ValueError(f"{field} must be a finite number in [0, 1]")
    return float(value)


def channel(value, field):
    if value is not None and (not isinstance(value, str) or value not in CHANNELS):
        raise ValueError(f"{field} must be R, G, B, A or null")
    return value


def unique_pairs(items):
    output = {}
    for key, value in items:
        if key in output:
            raise ValueError(f"Duplicate JSON key: {key!r}")
        output[key] = value
    return output


def load_config(path):
    if path is None:
        return {}
    with path.open(encoding="utf-8-sig") as source:
        config = json.load(source, object_pairs_hook=unique_pairs)
    if not isinstance(config, dict) or set(config) != {"materials"} or not isinstance(config["materials"], dict):
        raise ValueError("Rules must be an object containing only a materials object")
    rules = {}
    for name, rule in config["materials"].items():
        key = alias(name)
        if key in rules:
            raise ValueError(f"Case-insensitive duplicate material rule: {name!r}")
        if not isinstance(rule, dict) or set(rule) - RULE_KEYS:
            raise ValueError(f"Unknown rule key or invalid rule for {name!r}")
        if "metallic" in rule and "metallic_mask" in rule:
            raise ValueError(f"Specify only one of metallic and metallic_mask for {name!r}")
        for field in ("roughness", "metallic"):
            if field in rule:
                bounded(rule[field], f"{name}:{field}")
        for field in ("smoothness_channel", "specular_channel"):
            if field in rule:
                channel(rule[field], f"{name}:{field}")
        if "metallic_mask" in rule:
            m = rule["metallic_mask"]
            if not isinstance(m, dict) or set(m) != {"path", "channel"}:
                raise ValueError(f"Specify metallic_mask.path and metallic_mask.channel for {name!r}")
            safe_relative(m["path"])
            if channel(m["channel"], "metallic_mask.channel") is None:
                raise ValueError("metallic_mask.channel cannot be null")
        rules[key] = rule
    return rules


def gather(root):
    groups = defaultdict(list)
    skipped = []
    for dirname, dirs, names in os.walk(root, followlinks=False):
        folder = Path(dirname)
        safe_dirs = []
        for name in sorted(dirs):
            p = folder / name
            if p.is_symlink() or getattr(p.lstat(), "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0):
                skipped.append(p.relative_to(root).as_posix())
            else:
                safe_dirs.append(name)
        dirs[:] = safe_dirs
        for name in sorted(names):
            p = folder / name
            ext = p.suffix.lower()
            if ext not in EXTENSIONS:
                continue
            match = re.fullmatch(r"(.+)_([dns])", p.stem, re.IGNORECASE)
            if not match:
                continue
            rel = p.relative_to(root)
            if p.is_symlink() or not p.is_file():
                skipped.append(rel.as_posix())
                continue
            rel_id = rel.with_name(match.group(1)).as_posix()
            try:
                key = alias(rel_id)
            except ValueError:
                skipped.append(rel.as_posix())
                continue
            groups[key].append((rel_id, TYPES[match.group(2).lower()], rel.as_posix()))
    return dict(sorted(groups.items())), sorted(skipped)


def local_file(root, label):
    rel = safe_relative(label)
    p = root
    for part in rel.parts:
        p = p / part
        try:
            st = p.lstat()
        except FileNotFoundError:
            raise ValueError(f"Missing texture: {label!r}") from None
        if stat.S_ISLNK(st.st_mode) or getattr(st, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0):
            raise ValueError(f"Linked texture path not followed: {label!r}")
    if not p.is_file() or p.suffix.lower() not in EXTENSIONS:
        raise ValueError(f"Texture is not a regular PNG or DDS file: {label!r}")
    return p


def open_map(root, label):
    with Image.open(local_file(root, label)) as img:
        if img.format not in {"PNG", "DDS"} or img.width * img.height > MAX_PIXELS:
            raise ValueError(f"Invalid format or greater than {MAX_PIXELS:,} pixels: {label!r}")
        if img.mode not in {"RGB", "RGBA", "L", "LA"}:
            raise ValueError(f"Expected 8-bit RGB(A) or grayscale data: {label!r} ({img.mode})")
        return img.copy()


def extract(img, name):
    if name in img.getbands():
        return img.getchannel(name)
    if name == "R" and "L" in img.getbands():
        return img.getchannel("L")
    raise ValueError(f"Map does not contain channel {name}")


def byte(value):
    return int(math.floor(value * 255 + .5))


def make_material(root, stage, key, members, rule, layout):
    names = {m[0] for m in members}
    variants = defaultdict(list)
    for _, role, path in members:
        variants[role].append(path)
    notes = []
    record = {"id": sorted(names)[0], "inputs": dict(sorted(variants.items())), "warnings": notes}
    ambiguous = [role for role, files in sorted(variants.items()) if len(files) > 1]
    if len(names) != 1 or ambiguous:
        notes.append(f"Skipped ambiguous texture set or casing: {', '.join(ambiguous) or 'material ID'}")
        return record

    spec_label = next(iter(variants["spec_gloss"]), None)
    smooth_ch = rule.get("smoothness_channel", "G" if layout == "fo4-specgloss" else None)
    spec_ch = rule.get("specular_channel", "R" if layout == "fo4-specgloss" else None)
    fallback_r = bounded(rule.get("roughness", 0.65), f"{key}:roughness")
    default_m = bounded(rule.get("metallic", 0), f"{key}:metallic")
    rough = spec = metal = None
    size = None
    rough_source = f"constant {fallback_r}"
    metal_source = f"constant {default_m}"
    spec_source = None
    if spec_label and (smooth_ch or spec_ch):
        try:
            image = open_map(root, spec_label)
            size = image.size
            for name, target in ((smooth_ch, "roughness"), (spec_ch, "specular")):
                if not name or (target == "roughness" and "roughness" in rule):
                    continue
                try:
                    src = extract(image, name)
                    if target == "roughness":
                        rough = src.point(list(range(255, -1, -1)))
                        rough_source = f"1 - {spec_label}#{name}"
                    else:
                        spec, spec_source = src, f"{spec_label}#{name} (legacy scalar, not calibrated F0)"
                except ValueError as exc:
                    notes.append(f"{target}: {exc}")
        except (ValueError, OSError, Image.DecompressionBombError, NotImplementedError) as exc:
            notes.append(f"Could not use spec/gloss ({type(exc).__name__})")
    elif spec_label:
        notes.append("Spec/gloss channels not confirmed; no channel used")
    else:
        notes.append("No _s map; roughness fallback applies unless overridden")
    if rough is None and smooth_ch and "roughness" not in rule and spec_label:
        notes.append("Missing usable smoothness channel; used fallback roughness")

    if "metallic_mask" in rule:
        m = rule["metallic_mask"]
        try:
            mask = extract(open_map(root, m["path"]), m["channel"])
            if size and size != mask.size:
                notes.append("Metallic mask size differs; no resize, used metal=0")
            else:
                metal, size = mask, mask.size
                metal_source = f"{m['path']}#{m['channel']} (explicit mask)"
        except (ValueError, OSError, Image.DecompressionBombError, NotImplementedError) as exc:
            notes.append(f"Could not use explicit metallic mask ({type(exc).__name__}); used metal=0")

    if size is None:
        for role in ("base_color", "normal", "spec_gloss"):
            if variants[role]:
                try:
                    size = open_map(root, variants[role][0]).size
                    break
                except (ValueError, OSError, Image.DecompressionBombError, NotImplementedError):
                    notes.append(f"Cannot read {role} dimensions")
    if size is None:
        notes.append("No readable dimensions; no maps generated")
        return record

    if rough is None:
        rough = Image.new("L", size, byte(fallback_r))
    if metal is None:
        metal = Image.new("L", size, byte(default_m))
    orm = Image.merge("RGB", (Image.new("L", size, 255), rough, metal))
    dest = safe_relative(record["id"])
    outputs = {}
    for image, suffix, role in [(orm, "_orm.png", "orm"), (spec, "_legacy_spec.png", "legacy_specular")]:
        if image is None:
            continue
        rel = PurePosixPath("maps") / dest.with_name(dest.name + suffix)
        out = stage.joinpath(*rel.parts)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("xb") as file:
            image.save(file, format="PNG", optimize=False, compress_level=6)
        outputs[role] = rel.as_posix()
    record.update({"size": list(size), "outputs": outputs, "linear_data": True,
                   "roughness_source": rough_source, "metallic_source": metal_source,
                   "specular_source": spec_source, "occlusion_source": "constant 1 (not baked)"})
    return record


def convert(input_dir, output_dir, rules, layout):
    src = input_dir.resolve(strict=True)
    if not src.is_dir():
        raise ValueError("Input must be a directory")
    out = output_dir.resolve()
    if output_dir.is_symlink() or out.exists() or out.is_relative_to(src) or src.is_relative_to(out):
        raise ValueError("Output must be a new directory separate from the input tree")
    if not out.parent.is_dir():
        raise ValueError("Output parent must already exist")
    groups, skipped = gather(src)
    if not groups:
        raise ValueError("No matching loose *_d, *_n, or *_s PNG/DDS textures")
    stage = Path(tempfile.mkdtemp(prefix=".f4pbr-", dir=out.parent))
    committed = False
    try:
        # Keep the stage private, and claim the final directory exclusively.
        entries = [make_material(src, stage, key, members, rules.get(key, {}), layout)
                   for key, members in groups.items()]
        report = {"schema": "f4enhanced-loose-pbr-v1", "layout": layout,
                  "orm_channels": {"R": "occlusion=1", "G": "roughness", "B": "metallic"},
                  "inputs_skipped": skipped, "unused_rules": sorted(set(rules) - set(groups)),
                  "materials": entries}
        (stage / "manifest.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                                             encoding="utf-8", newline="\n")
        out.mkdir()
        owned = []
        try:
            for file in sorted(stage.iterdir()):
                dst = out / file.name
                if dst.exists() or dst.is_symlink():
                    raise ValueError(f"Unexpected output collision: {file.name}")
                file.rename(dst)
                owned.append(dst)
            committed = True
        finally:
            if not committed:
                # Only move back entries this run moved, never remove unrelated paths.
                for path in reversed(owned):
                    path.rename(stage / path.name)
                try:
                    out.rmdir()
                except OSError:
                    pass
    finally:
        shutil.rmtree(stage)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="loose user-exported texture root")
    parser.add_argument("output", type=Path, help="new directory outside input root")
    parser.add_argument("--layout", choices=("conservative", "fo4-specgloss"), default="conservative",
                        help="fo4-specgloss explicitly asserts _s R=legacy specular, G=smoothness")
    parser.add_argument("--rules", type=Path, help="optional per-material JSON overrides")
    args = parser.parse_args()
    try:
        report = convert(args.input, args.output, load_config(args.rules), args.layout)
    except (ValueError, OSError) as exc:
        parser.exit(2, f"pbr conversion: {exc}\n")
    written = sum(bool(m.get("outputs")) for m in report["materials"])
    print(f"{written} of {len(report['materials'])} material sets converted; see manifest.json")
    return 0 if written else 1


if __name__ == "__main__":
    raise SystemExit(main())
