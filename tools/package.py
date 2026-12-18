#!/usr/bin/env python3
"""Build a reproducible UTF-8, text-only ZIP with a fixed packaging allowlist."""
import argparse
import hashlib
from pathlib import Path, PurePosixPath
import re
import stat
import zipfile

BUILD_VERSION = re.compile(r"v(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)(?:-[0-9A-Za-z]+(?:[.-][0-9A-Za-z]+)*)?")
TECHNIQUE = "Fallout4ScreenReflections"
SHADER = f"reshade-shaders/Shaders/{TECHNIQUE}.fx"
PRESET = f"{TECHNIQUE}.ini"
REQUIRED = (SHADER, PRESET, "README.md", "INSTALL.md", "LICENSE")


def read_file(root, name):
    rel = PurePosixPath(name)
    if rel.is_absolute() or ".." in rel.parts or "\\" in name:
        raise ValueError(f"unsafe archive name: {name}")
    file = root
    for part in rel.parts:
        file = file / part
        if file.is_symlink():
            raise ValueError(f"symlink rejected: {name}")
    if not file.is_file():
        raise ValueError(f"required file missing: {name}")
    data = file.read_bytes()
    if not data or len(data) > 1024 * 1024 or b"\x00" in data:
        raise ValueError(f"not a normal text asset: {name}")
    try:
        # Normalize text across Windows and POSIX, not just permissions/times.
        return data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n").encode()
    except UnicodeError as exc:
        raise ValueError(f"not UTF-8: {name}") from exc


def validate(blobs):
    if not re.search(rf"\btechnique\s+{TECHNIQUE}\b", blobs[SHADER].decode()):
        raise ValueError("the preset's technique is missing from the shader")
    entry = f"{TECHNIQUE}@{TECHNIQUE}.fx"
    for key in ("Techniques", "TechniqueSorting"):
        matching = re.findall(rf"(?m)^{key}\s*=\s*([^\n]*)", blobs[PRESET].decode())
        if len(matching) != 1 or entry not in [x.strip() for x in matching[0].split(",")]:
            raise ValueError(f"preset must name {entry} in {key}")


def build(root, dest, tag=None):
    if tag is not None and not BUILD_VERSION.fullmatch(tag):
        raise ValueError("invalid version tag (expected vMAJOR.MINOR.PATCH[-suffix])")
    notes = () if tag is None else (f"docs/releases/{tag}.md",)
    optional = tuple(name for name in ("docs/ROADMAP.md", "docs/QA.md", "docs/CONTACT-AO.md", "docs/AO-ACCEPTANCE.md", "docs/DLSS-SPIKE.md") if (root / name).exists())
    blobs = {name: read_file(root, name) for name in REQUIRED + notes + optional}
    validate(blobs)
    if notes and len(blobs[notes[0]].strip()) < 80:
        raise ValueError("release notes are missing substantive content")
    dest.mkdir(parents=True, exist_ok=True)
    label = tag if tag is not None else "snapshot"
    archive = dest / f"Fallout4ScreenReflections-{label}.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_STORED) as output:
        for name, blob in sorted(blobs.items()):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            output.writestr(info, blob, compress_type=zipfile.ZIP_STORED)
    with zipfile.ZipFile(archive) as check:
        if check.namelist() != sorted(blobs) or check.testzip() is not None:
            raise ValueError("ZIP inventory or CRC verification failed")
        if any(check.read(name) != blob for name, blob in blobs.items()):
            raise ValueError("ZIP byte round-trip failed")
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(".zip.sha256").write_bytes(f"{digest}  {archive.name}\n".encode())
    return archive


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--out", type=Path, default=Path("dist"))
    parser.add_argument("--tag")
    args = parser.parse_args()
    try:
        path = build(args.root, args.out, args.tag)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"package error: {exc}\n")
    print(path)


if __name__ == "__main__":
    main()
