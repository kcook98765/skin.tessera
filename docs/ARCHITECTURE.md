# Architecture

> **Historical design note.** This documents Tessera's early implementation under its internal working name, Mosaic. See the [current Tessera design guide](TESSERA-DESIGN.md).

`skin.mosaic` replaces Home and retains the standard windows from the Kodi 21.3 Omega Estuary baseline. Mosaic Home launches `script.mosaic.layout` and keeps a manual entry and Settings available. Baseline attribution and licenses travel with the skin.

The companion is a native Python WindowXML launcher. It owns the only custom home surface. Its focus and edit states share the same tile visuals. Native settings, library views, weather and add-ons use Kodi's standard windows. Both packages run on Kodi without Lab connectivity.

| Layer | Responsibility |
| --- | --- |
| Home XML | Native startup and fallback navigation |
| Launcher and renderer | Kodi actions, persistent controls, visual transitions and D-pad focus |
| Grid and presets | Immutable snapshots, rectangle occupancy, directional selection and explicit moves |
| Layout store | Per-profile versions, bounded validation, atomic replacement and prior valid backup |
| Content catalog and adapter | Allowlisted destinations and bounded local library requests |
| Toolkit and Lab | Development and native qualification on a separate managed Kodi instance |

The animation experiment uses retained native XML control groups, a 180 ms clocked interpolation and a foreground face for picked-up tiles. Native focus can remain on a stable target while visuals move. Both members of a swap can move. Subsequent input retargets from the current interpolated position. No skin reload is needed for a move. The reduced-motion path snaps to the target.

Kodi delivers Python actions after native action handling, so the renderer keeps directional ownership coherent with the native focus graph. Kodi callbacks queue intent. The script event pump applies visual state and performs the small local commit outside callbacks. The script exits its full-screen window before delegating ordinary native destinations and checks the foreground before dispatch.

Grid moves advance a selected anchor by one cell. Empty regions accept a fit. A single blocking tile may swap into the former anchor if both rectangles fit. Multiple blockers, incompatible swaps and boundaries return an understandable refusal. Resize previews can relocate one blocker within a bounded 4×4 search. An explicit arrange operation can re-pack shapes and preserve size. See [layout format](LAYOUT.md) and [upstream API research](RESEARCH.md).
