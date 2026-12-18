# QA and release checklist

## Automated coverage

- Run `python3 -m unittest discover -s tests -v` from the repository root.
- `bash tools/build_reshadefx_linux.sh /tmp/f4-reshadefx` builds an upstream ReShadeFX 6.6.2 offline parser at pinned commits and generates HLSL Shader Model 5 for both ordinary and reversed depth.
- `python3 tools/package.py --out dist` writes a ZIP + SHA-256. The fixed allowlist prevents accidental inclusion of executables, DLLs and unapproved assets. The release workflow repeats and compares the build byte for byte.
- `bash tools/validate_dxbc_linux.sh` verifies SHA-256 for the pinned ReShade Testing Initiative compiler and matching header, then compiles all six shader entry points to SM5 DXBC at 1080p, 1440p and 4K, with both ordinary and reversed depth.
- `python3 tests/verify_geometry.py` checks projection, a synthetic intersection, invalid sky and off-screen rejection.
- These are offline checks. They do not launch the game, compare images, measure FPS, or test NVIDIA features.

## Windows / Fallout 4 (manual)

See also [contact AO acceptance](AO-ACCEPTANCE.md).

1. Record Fallout4.exe version, ReShade version, GPU, driver, native resolution, render scale, SDR/HDR, and any competing graphics injector. Test clean DX11 ReShade first.
2. Launch Fallout 4, confirm the effect compiles in the ReShade overlay, and record any `ReShade.log` error. Verify DisplayDepth matches the current camera in an interior and outside. Do not guess the depth reversal setting.
3. At fixed camera angles, compare off/on for wet ground or another suitable surface, a bright-lit interior, daylight, and a night exterior. Rotate/pan to check missing off-screen reflections and screen-edge fade.
4. Test no-depth fallback, keyboard toggling, low/high strength, reflection mask, HUD/menu, and leaving an interior. Test alt-tab, resolution change and load/save transitions. Test a DLC location only if it is installed; record which DLC rather than assuming.
5. For performance, compare frame time with effect off/on at the same screenshot position, then on a reproducible 30–60 second movement path. Record resolution, ray steps and percentiles.
6. If anything was not tested in game, say so. Do not claim DXR, NVIDIA DLSS, Ray Reconstruction, off-screen geometry, compatibility, or FPS that were not implemented and measured.

## Publication

Create a detailed `docs/releases/vX.Y.Z.md` before updating `RELEASE_VERSION` on the default branch or pushing the matching tag. It should include features, fixes, validation scope, known limitations, and an installation link. A new release version on the default branch or a manually pushed version tag is the release trigger. Pull requests cannot publish. The tag job only publishes a GitHub **prerelease**, and only if validation and artifact checks pass. No recurring worker is created. Do not overwrite an existing version; fix forward with a new tag.
