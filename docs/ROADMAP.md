# Remaining experiments

| Feature | Feasibility and design direction |
| --- | --- |
| Pages and folders | Kodi Python can present another grid inside the same WindowXML. A reusable state model would store stable page IDs and one stable folder reference per tile. Keep Back at a single level and validate cross-page moves before persistence. Medium effort. |
| Duplicate and change content | Split a tile instance ID from its content reference. Move existing keys into typed catalog entries during migration, then allow multiple instances pointing to one reference. Medium effort. |
| Add from Kodi context menus | Kodi's `kodi.context.item` extension supplies a scoped ListItem. Start with local movie and episode database IDs. Verify that the active profile permits the operation and give feedback when the grid is full. A universal add-on directory importer needs validation and replay rules for provider URLs. Medium to high effort. [Kodi context item extension](https://kodi.wiki/view/Context_Item_Add-ons) |
| PVR, weather and Now Playing widgets | Use Kodi's runtime capabilities and current info labels or typed JSON-RPC queries. Test with explicitly admitted synthetic or spare capacity. An empty PVR installation can still show an honest unavailable state. Medium effort. [Omega JSON-RPC methods](https://github.com/xbmc/xbmc/blob/21.3-Omega/xbmc/interfaces/json-rpc/schema/methods.json) |
| Custom artwork and layout transfer UI | Prefer typed library artwork references or profile-local files. The portable v2 JSON can already be copied between stopped profiles. A remote file picker needs accurate origin and format preview before replacing a layout. Medium effort. |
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
