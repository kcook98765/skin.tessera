"""RunScript(script.mosaic.layout) entry point for Kodi Omega."""

from pathlib import Path
import sys

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from resources.lib.gridstore import GridStore
from resources.lib.launcher import auto_allowed, run_window
from resources.lib.layout import BY_KEY
from resources.lib.presets import FACTORY


def main():
    auto = 'auto' in sys.argv[1:]
    if auto and not auto_allowed():
        return  # deferred Home onload after a native shortcut was already opened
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
        last_key = home.getProperty('Mosaic.ReturnKey')
        target = run_window(str(root), GridStore(profile, default=FACTORY), last_key, auto)
        if target in BY_KEY and xbmcgui.getCurrentWindowId() == caller:
            # Keep the guard until Kodi has processed the handoff. This wait is
            # on the script thread after the XML exits, never inside onClick.
            home.setProperty('Mosaic.ReturnKey', target)
            xbmc.executebuiltin(BY_KEY[target].action, True)
    finally:
        home.clearProperty("MosaicActive")


if __name__ == "__main__":
    main()
