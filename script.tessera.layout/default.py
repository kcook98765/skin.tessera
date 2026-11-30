"""RunScript(script.tessera.layout) entry point for Kodi Omega."""

from pathlib import Path
import sys

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from resources.lib.canvasstore import CanvasStore
from resources.lib.launcher import auto_allowed, claim_startup, run_window
from resources.lib.layout import BY_KEY


def main():
    args = sys.argv[1:]
    if len(args) == 2 and args[0] == 'add-info' and args[1] in ('item', 'actor'):
        from add_to_tessera import add_info
        add_info(args[1])
        return
    auto = 'auto' in sys.argv[1:]
    if auto and not auto_allowed():
        return  # deferred Home onload after a native shortcut was already opened
    home = xbmcgui.Window(10000)
    # Home.xml also tests this property on load. Keep it through the intermediate
    # return to Home so closing the script doesn't recursively launch the script.
    if home.getProperty("TesseraActive"):
        return
    home.setProperty("TesseraActive", "true")
    try:
        startup_until = claim_startup(home) if auto else None
        addon = xbmcaddon.Addon()
        profile = Path(xbmcvfs.translatePath(addon.getAddonInfo("profile")))
        root = Path(xbmcvfs.translatePath(addon.getAddonInfo("path")))
        if not root.is_absolute():
            xbmc.log("[Tessera] Add-on path did not resolve to a local install", xbmc.LOGERROR)
            return
        caller = xbmcgui.getCurrentWindowId()
        last_key = home.getProperty('Tessera.ReturnKey')
        target = run_window(str(root), CanvasStore(profile), last_key, auto, startup_until)
        if target in BY_KEY and xbmcgui.getCurrentWindowId() == caller:
            # Keep the guard until Kodi has processed the handoff. This wait is
            # on the script thread after the XML exits, never inside onClick.
            home.setProperty('Tessera.ReturnKey', target)
            xbmc.executebuiltin(BY_KEY[target].action, True)
    finally:
        home.clearProperty("TesseraActive")


if __name__ == "__main__":
    main()
