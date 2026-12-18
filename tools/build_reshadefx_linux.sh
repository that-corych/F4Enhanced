#!/usr/bin/env bash
# Build the upstream offline ReShade FX compiler without linking an injector.
set -euo pipefail
work=${1:?usage: build_reshadefx_linux.sh OUTPUT-DIRECTORY [SHADER.FX]}
shader=${2:-$(pwd)/reshade-shaders/Shaders/Fallout4ScreenReflections.fx}
shader=$(realpath "$shader")
mkdir -p "$work"
work=$(cd "$work" && pwd)
reshade=7d13ead8f630d045b9e7e2ac2ce18b2e7e5b25c3 # upstream v6.6.2
headers=fd0022170615ce0d8162d219bff07232fa6dd84f # upstream ReShade.fxh
fetch_at() {
    local path=$1 remote=$2 revision=$3
    if [[ -d "$path/.git" ]] && [[ $(git -C "$path" rev-parse HEAD 2>/dev/null) == "$revision" ]]; then
        return
    fi
    git init -q "$path"
    git -C "$path" fetch -q --depth=1 "$remote" "$revision"
    [[ $(git -C "$path" rev-parse FETCH_HEAD) == "$revision" ]]
    git -C "$path" checkout -q --detach FETCH_HEAD
}
fetch_at "$work/reshade" https://github.com/crosire/reshade.git "$reshade"
git -C "$work/reshade" submodule update --init --depth=1 deps/spirv
fetch_at "$work/shaders" https://github.com/crosire/reshade-shaders.git "$headers"
printf '%s\n' '#define VERSION_MAJOR 6' '#define VERSION_MINOR 6' '#define VERSION_REVISION 2' '#define VERSION_STRING_PRODUCT "6.6.2"' > "$work/version.h"
(
    cd "$work/reshade"
    "${CXX:-g++}" -std=c++17 -O1 -include strings.h -Dstricmp=strcasecmp -Dstrnicmp=strncasecmp \
        -I "$work" -I source -I deps/spirv/include/spirv/unified1 tools/fxc.cpp \
        source/effect_{lexer,expression,parser_exp,parser_stmt,preprocessor,symbol_table,codegen_glsl,codegen_hlsl,codegen_spirv}.cpp \
        -o "$work/reshadefxc"
)
for depth in 0 1; do
    "$work/reshadefxc" --hlsl --shader-model 50 --width 1920 --height 1080 \
        -D __RENDERER__=0xb000 -D BUFFER_COLOR_SPACE=1 -D RESHADE_DEPTH_INPUT_IS_REVERSED="$depth" \
        -I "$work/shaders/Shaders" "$shader" > "$work/reversed-$depth.hlsl"
    [[ -s "$work/reversed-$depth.hlsl" ]]
done
printf 'ReShadeFX v6.6.2 parsed both depth variants and emitted Shader Model 5 HLSL.\n'
