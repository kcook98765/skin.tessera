# Remaining experiments

| Feature | Feasibility and design direction |
| --- | --- |
| Folders and page transitions | Connected pages now use stable page IDs. Reuse the page/grid model for a one-level folder. Prototype a second visual pool to keep outgoing tiles visible during page transitions, then stress-test repeated changes. Medium effort. |
| Tile duplication and classic shortcut content | Custom tiles have independent IDs and editable content. Add a one-command duplicate preview. A classic shortcut can be replaced by a custom tile through the existing remove and add operations. Medium effort. |
| Add from Kodi context menus | Kodi's `kodi.context.item` extension supplies a scoped ListItem. Start with local movie and episode database IDs. Verify that the active profile permits the operation and give feedback when the grid is full. A universal add-on directory importer needs validation and replay rules for provider URLs. Medium to high effort. [Kodi context item extension](https://kodi.wiki/view/Context_Item_Add-ons) |
| PVR, weather and Now Playing widgets | The providers expose native labels or typed JSON-RPC queries. Expand qualification on admitted data sources and investigate schedule cards and internal widget navigation. Medium effort. [Omega JSON-RPC methods](https://github.com/xbmc/xbmc/blob/21.3-Omega/xbmc/interfaces/json-rpc/schema/methods.json) |
| Custom artwork and layout transfer UI | The portable v3 canvas JSON can be copied between stopped profiles. Add profile-local artwork import and a remote file picker with format, origin and placement previews. Medium effort. |
| Native programmatic animation | Existing control setters and XML conditions are sufficient for the experiment. Better upstream support would expose a retained animation handle, current rendered geometry, atomic bounds changes and interruptible transitions. Experiment against a standalone add-on before proposing any Kodi change. High effort. |
| Full automatic reflow | The current editor keeps collision outcomes local. At most one blocker can relocate for a resize. A larger packing operation needs a clear preview, deterministic ordering and a reversible change across pages. Medium effort after more remote usability testing. |

## Platform qualification order

1. Retest the exact packages on a standard Linux Kodi installation using a second ordinary Kodi profile.
2. Check Piers on a reviewed private runtime, including XML dialogs, fonts, shutdown and return from native media. The prototype bundles Omega's standard-window XML. Piers may need matching template updates. [Skinning engine changes](https://kodi.wiki/view/Changes_To_The_Skinning_Engine)
3. Test Android TV and NVIDIA Shield with the device's physical remote. Verify Back, Select, repeats, playback return and Android profile paths. [Kodi userdata locations](https://kodi.wiki/view/Userdata)
4. Exercise LibreELEC and Windows profile storage and atomic replacement, then compare 720p, 1080p and overscan. On lower-power hardware, measure input-to-visible latency and frame pacing with warm and cold artwork before adjusting the animation budget.

## Kodi Lab observations

The managed skin activation receipt expects window 10000 at readiness. A skin can successfully load and automatically activate another Kodi window. The normal Kodi Interface picker and native Yes confirmation let us qualify that scenario. A future Lab validation could keep its exact installed-skin checks while admitting an explicitly supplied expected native window.

The guarded direct deployment path expects native installation for manifest edits. A companion installed as a dependency can also require the exact prior ZIP as its source baseline. The campaign retained the first receipts and used matching manifest bytes for development-only source iterations. Released ZIPs retain their full metadata.
