"""Context extension entry and DialogVideoInfo dispatch contract for default.py.

Before taking TesseraActive or opening Home, default.py dispatches only the
exact argv[1:] pairs ['add-info', 'item'] and ['add-info', 'actor'] to
add_info(sys.argv[2]) and returns. No title, path, name or DB ID in argv.
Running this file as the context extension instead consumes Kodi's sys.listitem.
"""

from pathlib import Path
import sys

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from resources.lib import adding, canvas_content, context_source
from resources.lib.canvasstore import CanvasStore


def _choose_subject(dialog, source):
    options = context_source.choices(source)
    if len(options) == 1 and options[0][1]['kind'] == source[0]:
        return options[0][1]
    idx = dialog.select('Add to Tessera · Choose content', [label for label, _ in options])
    return options[idx][1] if 0 <= idx < len(options) else None


def _add_allowed():
    return xbmc.getSkinDir() == 'skin.tessera' and not xbmc.getCondVisibility(
        'System.AddonIsEnabled(script.mosaic.layout)')


def _run(choose):
    if not _add_allowed():
        return
    dialog = xbmcgui.Dialog()
    try:
        home = xbmcgui.Window(10000)
        profile = xbmcaddon.Addon('script.tessera.layout').getAddonInfo('profile')
        store = CanvasStore(Path(xbmcvfs.translatePath(profile)))
        def busy():
            if not _add_allowed():
                raise adding.AddError('Select the Tessera skin and disable Mosaic Home to add from the library.')
            return home.getProperty('TesseraActive')

        saved = adding.run_add(store, dialog, busy,
                               lambda: choose(dialog), canvas_content.page_members)
        if saved:
            dialog.notification('Tessera', 'Added to the canvas.')
    except adding.AddError as error:
        dialog.ok('Add to Tessera', str(error))
    except (AttributeError, TypeError, RuntimeError, ValueError, OSError, RecursionError):
        # Raw errors can contain media paths, profile locations or native data.
        dialog.ok('Add to Tessera', 'Could not verify the selection or save this canvas. Open Add to Tessera again.')


def add_info(route):
    def choose(dialog):
        if route not in ('item', 'actor') or not xbmc.getCondVisibility('Window.IsModalDialogTopmost(movieinformation)'):
            raise adding.AddError('Open video information for a library item first.')
        label = xbmc.getInfoLabel
        actor = label('Container(50).ListItem.Label') if route == 'actor' else None
        source = context_source.from_info(label)
        if route == 'actor':
            return context_source.selected_actor(source, actor)
        return _choose_subject(dialog, source)

    _run(choose)


def add_context():
    def choose(dialog):
        folder = xbmc.getInfoLabel('Container.FolderPath')
        window = 'music' if folder.lower().startswith('musicdb://') else 'videos'
        if not xbmc.getCondVisibility(f'Window.IsActive({window})'):
            raise adding.AddError(context_source.INVALID)
        source = context_source.from_listitem(getattr(sys, 'listitem', None), folder,
                                              xbmc.getInfoLabel('Container.PluginName'))
        return _choose_subject(dialog, source)

    _run(choose)


if __name__ == '__main__':
    add_context()
