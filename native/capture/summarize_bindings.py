"""Rank texture bindings by repeated use across captured frames. No semantic guesses are asserted."""
import argparse
import csv
from collections import defaultdict
from pathlib import Path

MOTION_VIEW_FORMATS = frozenset({16, 34, 37})  # DXGI R32G32_FLOAT, R16G16_FLOAT, R16G16_SNORM.
ROLES = {1: "RTV", 2: "DSV", 3: "SRV", 4: "BackBuffer"}
MAX_ROWS = 4040


def summarize(path):
    ids, back = defaultdict(lambda: {"roles": set(), "frames": set(), "views": set()}), set()
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        first = stream.readline()
        if not first.startswith("# f4enhanced-d3d11-bindings-v1;"):
            raise ValueError("not a F4Enhanced texture binding capture")
        for idx, row in enumerate(csv.DictReader(stream)):
            if idx >= MAX_ROWS:
                raise ValueError("capture exceeds size limit")
            kind = int(row["kind"])
            width, height = (int(row[k]) for k in ("width", "height"))
            if kind not in ROLES or not (1 <= width <= 32768 and 1 <= height <= 32768):
                raise ValueError("invalid binding kind or extent")
            if kind == 4:
                back.add((width, height))
                continue
            else:
                key = (int(row["local_resource_id"]), width, height, int(row["samples"]), int(row["format"]))
                item = ids[key]
                item["roles"].add(ROLES[kind])
                item["views"].add(int(row["view_format"]))
                item["frames"].add(int(row["frame"]))
    matches = [
        (key, val) for key, val in ids.items()
        if ("DSV" in val["roles"]) or {"RTV", "SRV"} <= val["roles"]
        or (bool(val["views"] & MOTION_VIEW_FORMATS) and "SRV" in val["roles"])
    ]
    return back, sorted(matches, key=lambda x: (-len(x[1]["frames"]), -x[0][1]*x[0][2], x[0][0]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture")
    args = parser.parse_args()
    try:
        back, matches = summarize(args.capture)
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"capture error: {exc}\n")
    print("Backbuffer sizes:", sorted(back))
    print("ID / pixels / samples / format / views / roles / seen frames")
    for (rid, width, height, samples, fmt), row in matches[:35]:
        print(f"{rid:4}  {width}x{height}  {samples}  {fmt}  {sorted(row['views'])}  "
              f"{'/'.join(sorted(row['roles']))}  {len(row['frames'])}")
    print("A compatible view format is only a candidate, not proof of motion, color, or pre-TAA timing.")


if __name__ == "__main__":
    main()
