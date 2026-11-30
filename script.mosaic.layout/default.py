"""RunScript(script.mosaic.layout) entry point for Kodi Omega."""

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
        store = LayoutStore(xbmcvfs.translatePath(addon.getAddonInfo("profile")))
        target = run_window(addon.getAddonInfo("path"), store)
        if target:
            # Keep the guard until Kodi has processed the handoff. This wait is
            # on the script thread after the XML exits, never inside onClick.
            xbmc.executebuiltin(target, True)
    finally:
        home.clearProperty("MosaicActive")


if __name__ == "__main__":
    main()
