"""RunScript(script.mosaic.layout) entry point for Kodi Omega."""

from pathlib import Path

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from resources.lib.launcher import run_window
from resources.lib.storage import LayoutStore


def main():
    home = xbmcgui.Window(10000)
    # Home.xml also tests this property on load. Keep it through the intermediate
    # return to Home so closing the script doesn't recursively launch the script.
    if home.getProperty("MosaicActive"):
        return
    home.setProperty("MosaicActive", "true")
    try:
        addon = xbmcaddon.Addon()
        profile = Path(xbmcvfs.translatePath(addon.getAddonInfo("profile")))
        root = Path(xbmcvfs.translatePath(addon.getAddonInfo("path")))
        if not root.is_absolute():
            xbmc.log("[Mosaic] Add-on path did not resolve to a local install", xbmc.LOGERROR)
            return
        caller = xbmcgui.getCurrentWindowId()
        target = run_window(str(root), LayoutStore(profile), profile)
        if target and xbmcgui.getCurrentWindowId() == caller:
            # Keep the guard until Kodi has processed the handoff. This wait is
            # on the script thread after the XML exits, never inside onClick.
            xbmc.executebuiltin(target, True)
    finally:
        home.clearProperty("MosaicActive")


if __name__ == "__main__":
    main()
