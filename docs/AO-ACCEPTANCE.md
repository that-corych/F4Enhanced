# Contact AO acceptance

Automated tests are conservative synthetic geometry tests of the intended horizon/sample math and depth-gather behavior. They do not execute the game shader or establish visual compatibility. The DXBC gate enumerates every compiler entry point and verifies a fresh bytecode output for each, while also requiring the expected SSR, AO and vertex entry points so accidental removal does not pass.

Manual Fallout 4 DX11 test matrix:

| Scene / action | Expected result |
| --- | --- |
| Flat wall or floor lit evenly; AO mask | No obvious darkening/noise in the middle; no edge sampling border. |
| Interior room with a right-angle floor/wall joint and nearby props | Narrow, stable darkening near contact; not a frame-wide contrast shift. |
| Sky, unavailable depth, main menu, load screen | Off/apply views preserve the original frame when valid depth is unavailable. Mask can show black for no usable occlusion. |
| Foreground silhouette in front of distant landscape | No dark halo bleeding across the depth discontinuity. |
| Pan slowly around geometry, then move backward | Contact fades when samples leave the frame; no persistent temporal imprint. |
| Toggle AO independently of SSR; set strength to zero | AO is independently disabled, SSR still works when selected, and zero strength is a passthrough. |
| HUD, Pip-Boy, pause/menu, alt-tab and resolution switch | No overlay artifacts or obvious invalid-depth flashes; record issues rather than claiming UI support. |
| Record off/on comparison at 1080p, 1440p or 4K | Capture actual frame-time changes, not GPU estimates, using the same view/save settings. |
