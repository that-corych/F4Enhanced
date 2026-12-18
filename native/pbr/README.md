# F4Enhanced: offline PBR texture converter

Batch-convert loose user-exported texture sets to linear PBR data for a future renderer or offline authoring. This is **not** an in-game switch or a Bethesda material parser. It does not open BA2s, edit BGSM/BGEM/NIF, patch the renderer, embed game assets, or install anything.

## Run

Requires Python 3.10+ and [Pillow](https://pillow.readthedocs.io/en/stable/handbook/image-file-formats.html#dds). Install locally in a virtual environment:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe convert.py "D:\LooseTextures" "D:\GeneratedPBR"
```

Source and output must be separate, and the output directory must not already exist. Check the first few materials before batching a large library. For a known two-channel legacy map layout, explicitly choose it:

```powershell
.\.venv\Scripts\python.exe convert.py "D:\LooseTextures" "D:\GeneratedPBR" --layout fo4-specgloss --rules rules.example.json
```

The `fo4-specgloss` selection tells the program that **your** `*_s` maps have green smoothness and red legacy specular intensity. Verify the input or your extraction/authoring convention first. There is no channel autodetection; some custom maps differ. Default `conservative` assumes no channel semantics and uses roughness 0.65 and metalness 0 unless you specify rules.

- `*_d.dds/png`, `*_n.dds/png` and `*_s.dds/png` with the same case-insensitive base name in the same folder form one set. Include DLC folders when you want to keep same-named textures distinct. Distinct same-role inputs are **reported and skipped**, not chosen arbitrarily.
- The tool writes `maps/..._orm.png` with R=1 (neutral AO, **not baked**), G=roughness, B=metalness. Mark these data textures as **linear/non-color**. This follows the channel positions in [glTF’s material specification](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html#materials).
- When an explicit smoothness channel is usable, roughness is `1 − smoothness`, a first-pass remap, not a reconstruction of Fallout 4 BRDF parameters. A scalar `roughness` rule supersedes the inverted map. A disabled/missing channel or unsupported input yields fallback and a report warning.
- A usable explicit specular channel is copied to `*_legacy_spec.png`; it is not measured F0 and is **never** treated as metallic. Materials use metallic=0 unless an explicit scalar or same-resolution mask is supplied. Optional mask data is never resized automatically.
- The manifest records source paths, transforms, fallbacks and unused rules. Base-color and normal paths stay in the source files; their values, gamma, normal orientation, and alpha are **not changed**. Do not copy these packed ORM maps into `Data\Textures` expecting vanilla shaders to read them.
- Material IDs in the rules are input-root-relative, such as `Architecture/steelbeam` for `Architecture/steelbeam_s.dds`. Setting a channel to `null` disables the chosen layout for that channel. Use the sample rules as a format reference; do not assume their sample names/values match your files.

## Validation

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Synthetic PNG, DDS and BC5 fixtures exercise channels and unchanged originals; no Bethesda data is shipped. Actual encoded formats depend on Pillow and do not imply that every Fallout 4 texture is readable. Per-material wetness, transmission/alpha behavior, decals, emissives, material inheritance, asset bindings and runtime consumption require separate implementation and validation.
