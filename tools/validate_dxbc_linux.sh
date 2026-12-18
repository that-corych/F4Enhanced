#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
set -euo pipefail
export LC_ALL=C
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
stage="$(mktemp -d)"
trap 'rm -rf -- "$stage"' EXIT
cd "$stage"
curl --fail --silent --show-error --location --retry 2 --max-time 120 \
 https://github.com/CeeJayDK/ReShade-Testing-Initiative/releases/download/v6.8.0.7/reshade-testing-initiative-linux-x64.zip -o compiler.zip
printf '%s\n' 'e4d634de5d71b7d9136e73d77d2c0bef793bd7868184a1ce9179567916fb0406  compiler.zip' | sha256sum --check
unzip -q compiler.zip
mkdir includes
curl --fail --silent --show-error --location --retry 2 --max-time 60 \
 https://raw.githubusercontent.com/crosire/reshade-shaders/fd0022170615ce0d8162d219bff07232fa6dd84f/Shaders/ReShade.fxh -o includes/ReShade.fxh
printf '%s\n' '6dabfbbaf968c3871905d2ea17f96572ff7b1cec01310b5d0e5252b66b30174f  includes/ReShade.fxh' | sha256sum --check
shader="$root/reshade-shaders/Shaders/Fallout4ScreenReflections.fx"
for w in 1920 2560 3840; do
 h=$((w * 9 / 16))
 ./reshadefx_cli_fixed --dxbc --shader-model 50 --width "$w" --height "$h" --all-entry-points \
    -I "$stage/includes" -Fo "$stage/fo4-$w.cso" "$shader"
 for fn in F__F4SSR_Trace F__F4SSR_Composite F__PostProcessVS; do
  test -s "$stage/fo4-$w.$fn.cso"
  test "$(head -c 4 "$stage/fo4-$w.$fn.cso")" = DXBC
 done
 printf 'Verified 3 Shader Model 5 DXBC stages at %sx%s\n' "$w" "$h"
done
