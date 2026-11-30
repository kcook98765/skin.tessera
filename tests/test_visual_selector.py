"""Source-only checks of native select arguments and Tessera result routing."""

from importlib import import_module
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'script.tessera.layout'))
from resources.lib.content import Media
from resources.lib.visual_selector import (EMPTY_CELL, PROPERTY, BackdropSample, Preview, Row, TileSample, select,
                                           select_options)


class Item:
    def __init__(self, title, detail, *, offscreen):
        self.labels = (title, detail)
        self.offscreen = offscreen
        self.art, self.properties = {}, {}

    def setArt(self, art):
        self.art.update(art)

    def setProperty(self, key, value):
        self.properties[key] = value


class VisualSelectorTests(unittest.TestCase):
    def test_native_details_keep_duplicate_labels_in_order_and_preselect_original_index(self):
        art = 'image://%2fmedia%2fposter.png/'
        rows = [Row('Same title', '1995'), Row('Same title', '2024', Preview.local(art))]
        dialog = Mock()
        dialog.select.return_value = 1
        self.assertEqual(select(dialog, 'Movies', rows, list_item=Item, preselect=1), 1)
        title, entries = dialog.select.call_args.args
        self.assertEqual(title, 'Movies')
        self.assertEqual(dialog.select.call_args.kwargs, {'useDetails': True, 'preselect': 1})
        self.assertEqual([item.labels for item in entries], [('Same title', '1995'), ('Same title', '2024')])
        self.assertEqual(entries[1].art, {'thumb': art, 'icon': art})
        self.assertTrue(all(item.offscreen and item.properties['Tessera.VisualSelector'] == '1' for item in entries))

    def test_back_and_invalid_indices_never_return_the_preselected_item(self):
        dialog = Mock()
        rows = [Row('First'), Row('Second')]
        for result in (-1, -2, 2, None, False):
            with self.subTest(result=result):
                dialog.select.return_value = result
                self.assertIsNone(select(dialog, 'Select', rows, list_item=Item, preselect=1))
        for preselect in (-1, 2, True, None):
            with self.subTest(preselect=preselect):
                dialog.select.return_value = 0
                self.assertEqual(select(dialog, 'Select', rows, list_item=Item, preselect=preselect), 0)
                self.assertEqual(dialog.select.call_args.kwargs, {'useDetails': True})
        dialog.reset_mock()
        self.assertIsNone(select(dialog, 'Empty', [], list_item=Item))
        dialog.select.assert_not_called()

    def test_local_fallback_and_swatch_do_not_publish_remote_art(self):
        remote = 'image://https%3a%2f%2fexample.invalid%2fposter.jpg/'
        rows = [Row('Missing', 'Original detail', Preview.local(remote)),
                Row('Available', preview=Preview.local(remote, '/media/back.jpg')),
                Row('Accent', preview=Preview(color='FF9DECD9')),
                Row('Invalid swatch', preview=Preview(color='chartreuse'))]
        dialog = Mock()
        dialog.select.return_value = 0
        self.assertEqual(select(dialog, 'Browse', rows, list_item=Item), 0)
        missing, available, swatch, invalid = dialog.select.call_args.args[1]
        self.assertEqual(missing.labels[1], 'Original detail')
        self.assertEqual(missing.art, {})
        self.assertEqual(available.art['thumb'], '/media/back.jpg')
        self.assertEqual(swatch.properties['Tessera.VisualSelector.Color'], 'FF9DECD9')
        self.assertEqual(invalid.properties, missing.properties)

    def test_preview_is_runtime_scoped_to_marked_details_rows_in_default_layout(self):
        xml = ET.parse(ROOT / 'skin.tessera/xml/Includes_DialogSelect.xml')
        layouts = xml.findall('include')
        self.assertEqual([layout.get('name') for layout in layouts
                          if layout.findall(".//include[.='TesseraVisualSelectPreview']")],
                         ['DefaultDialogSelectLayout'])
        panel = xml.find("include[@name='TesseraVisualSelectPreview']/control")
        self.assertIn('Control.IsVisible(6)', panel.findtext('visible'))
        self.assertIn('Container(6).ListItem.Property(Tessera.VisualSelector)', panel.findtext('visible'))
        picture = next(control for control in panel.findall('control')
                       if 'Container(6).ListItem.Art(thumb)' in (control.findtext('texture') or ''))
        self.assertEqual(picture.findtext('aspectratio'), 'keep')

    def test_descriptor_sets_only_bounded_grid_properties_and_keeps_back_cancel(self):
        diagram = ['FF9DECD9', ''] + ['invalid'] * 14
        visual = {'detail': '15 free cells', 'cells': diagram, 'color': 'FF22313E'}
        dialog = Mock()
        dialog.select.return_value = -1
        self.assertIsNone(select_options(dialog, 'Page', ['Home'], [visual], 0, list_item=Item))
        item = dialog.select.call_args.args[1][0]
        self.assertEqual(item.labels, ('Home', '15 free cells'))
        self.assertEqual(item.properties[PROPERTY + '.Layout'], '1')
        self.assertEqual([item.properties[f'{PROPERTY}.Cell{i}'] for i in range(16)],
                         ['FF9DECD9'] + [EMPTY_CELL] * 15)
        self.assertNotIn(PROPERTY + '.Cell16', item.properties)

    def test_layer_diagram_scale_and_diffuse_are_independent_row_properties(self):
        dialog = Mock(select=Mock(return_value=1))
        tile = TileSample('1x1', 'trailing', 'Title', photo='/local/photo.jpg',
                          photo_diffuse='40FFFFFF', foreground_diffuse='80FFD48E')
        diagrams = [{'cells': ['FF9DECD9'] * 9}, {'scale': 50, 'color': 'FFFFFFFF'}, {'sample': tile}]
        self.assertEqual(select_options(dialog, 'Layers', ['Position', 'Size', 'Opacity'], diagrams, 0,
                                        list_item=Item), 1)
        pos, size, opacity = [item.properties for item in dialog.select.call_args.args[1]]
        self.assertEqual((pos[PROPERTY + '.Layout'], pos[PROPERTY + '.Cell8']), ('3', 'FF9DECD9'))
        self.assertNotIn(PROPERTY + '.Cell9', pos)
        self.assertNotIn(PROPERTY + '.Layout', size)
        self.assertEqual(size[PROPERTY + '.Scale'], '50')
        self.assertEqual(opacity[PROPERTY + '.PhotoDiffuse'], '40FFFFFF')
        self.assertEqual(opacity[PROPERTY + '.ForegroundDiffuse'], '80FFD48E')

    def test_composed_layers_are_row_local_and_current_marker_is_independent_of_focus(self):
        still = BackdropSample(base='/media/base.png', underlay='/media/fallback.jpg',
                               photo='/media/playing.jpg', shade='/media/soft.png')
        tile = TileSample('2x1', 'leading', 'A [B] title', 'MOVIE', '2020', photo_fit=True,
                          photo='https://example.invalid/remote.png', foreground='/media/cover.jpg', accent='FF9DECD9')
        dialog = Mock(select=Mock(return_value=1))
        previews = [{'detail': 'Active mode', 'sample': still, 'current': True, 'color': 'FF22313E'},
                    {'detail': 'Candidate', 'sample': tile}, {'detail': 'Plain row'}]
        self.assertEqual(select_options(dialog, 'Appearance', ['Still', 'Tile', 'Other'], previews, 0,
                                        list_item=Item), 1)
        current, candidate, plain = dialog.select.call_args.args[1]
        self.assertEqual(current.labels, ('Still', 'Current · Active mode'))
        self.assertEqual(candidate.labels, ('Tile', 'Candidate'))
        self.assertEqual(dialog.select.call_args.kwargs['preselect'], 0)
        self.assertEqual({key.removeprefix(PROPERTY + '.'): value for key, value in current.properties.items()
                          if key != PROPERTY}, {'Color': 'FF22313E', 'Sample': 'backdrop', 'Base': still.base,
                                              'Underlay': still.underlay, 'Photo': still.photo, 'Shade': still.shade})
        for key, value in {'Sample': 'tile', 'Title': 'A (B) title', 'Foreground': tile.foreground,
                           'Role': 'leading', 'Footprint': '2x1', 'PhotoFit': '1', 'Accent': tile.accent}.items():
            self.assertEqual(candidate.properties[PROPERTY + '.' + key], value)
        for key in ('Underlay', 'Photo', 'Layout'):
            self.assertNotIn(PROPERTY + '.' + key, candidate.properties)
        self.assertEqual(plain.properties, {PROPERTY: '1'})

    def test_composed_sample_xml_is_passive_and_only_reachable_from_marked_details_preview(self):
        xml = ET.parse(ROOT / 'skin.tessera/xml/Includes_DialogSelect.xml')
        includes = {node.get('name'): node for node in xml.findall('include')}

        def uses(node):
            return {include.get('content') or include.text for include in node.iter('include')} - {node.text}

        sample = 'TesseraVisualSelectSamples'
        panel = 'TesseraVisualSelectPreview'
        self.assertEqual([name for name, node in includes.items() if sample in uses(node)], [panel])
        self.assertEqual([name for name, node in includes.items() if panel in uses(node)],
                         ['DefaultDialogSelectLayout'])
        self.assertEqual({name for name, node in includes.items() if 'TesseraVisualSelectTileSample' in uses(node)},
                         {sample})
        self.assertEqual({control.get('type') for name, node in includes.items()
                          if name == sample or name.startswith(('TesseraVisualSelectTile', 'TesseraVisualSelectSample',
                                                                 'TesseraVisualSelectFramedArt'))
                          for control in node.iter('control')}, {'group', 'image', 'label'})
        tile, backdrop = includes[sample].findall('control[@type="group"]')
        self.assertIn(f'Container(6).ListItem.Property({PROPERTY}.Sample),tile', tile.findtext('visible'))
        self.assertIn(f'Container(6).ListItem.Property({PROPERTY}.Sample),backdrop', backdrop.findtext('visible'))
        geometry = [{p.get('name'): p.get('value') for p in item.findall('param')}
                    for item in tile.findall('include')]
        self.assertEqual([g['footprint'] for g in geometry], ['1x1', '2x1', '1x2', '2x2'])
        self.assertGreater(int(geometry[2]['height']), int(geometry[0]['height']))
        self.assertGreater(int(geometry[1]['width']), int(geometry[0]['width']))
        for g in geometry:
            self.assertEqual(int(g['trailing']) + int(g['rail']), int(g['width']))
        self.assertEqual([node.get('value') for node in backdrop.findall(".//param[@name='layer']")],
                         ['Base', 'Underlay', 'Photo', 'Shade'])
        self.assertEqual([node.text for node in includes['TesseraVisualSelectFramedArt'].iter('aspectratio')],
                         ['keep', 'scale'])


class VisualSourceTests(unittest.TestCase):
    def setUp(self):
        self.dialog = Mock()
        self.gui = SimpleNamespace(WindowXML=object, ListItem=Item, Dialog=lambda: self.dialog, Window=Mock())
        self.addon = Mock()
        modules = patch.dict(sys.modules, xbmc=SimpleNamespace(), xbmcgui=self.gui,
                             xbmcaddon=SimpleNamespace(Addon=self.addon), xbmcvfs=Mock())
        modules.start()
        self.addCleanup(modules.stop)
        self.launcher = import_module('resources.lib.launcher')
        self.canvas = self.launcher.canvas_content
        self.kodi = self.launcher.kodi_content
        self.resources = self.launcher.resource_art
        # Other source-only tests may have imported these adapters with other doubles.
        for module, name, value in ((self.canvas, 'xbmcgui', self.gui), (self.kodi, 'xbmcgui', self.gui),
                                    (self.resources, 'xbmcvfs', Mock())):
            override = patch.object(module, name, value)
            override.start()
            self.addCleanup(override.stop)

    def test_source_choice_returns_original_row_and_keeps_plain_action_menu(self):
        rows = [SimpleNamespace(title='Movie', reference={'movieid': 4}),
                SimpleNamespace(title='Movie', detail='2024', artwork='/local/movie.png', reference={'movieid': 7})]
        self.dialog.select.return_value = 1
        self.assertIs(self.launcher.source_choice(self.dialog, 'Playlist', rows), rows[1])
        entries = self.dialog.select.call_args.args[1]
        self.assertEqual(entries[0].labels, ('Movie', ''))
        self.assertEqual(entries[1].art['thumb'], '/local/movie.png')
        options = ['Play', 'Media details']
        self.launcher.Services.choose('Movie', options, 0)
        self.dialog.select.assert_called_with('Movie', options, preselect=0)

    def test_widget_preserves_resume_detail_and_routes_action_to_selected_native_id(self):
        cards = [Media('episode', 40, 'Pilot', '', 'Earlier show', '', 1),
                 Media('episode', 89, 'Pilot', '/art/pilot.jpg', 'Next show', '', 125)]
        self.dialog.select.side_effect = [1, 0]
        with patch.object(self.kodi, 'request', return_value='OK') as request:
            self.kodi.browse('continue-watching', cards)
        browse, action = self.dialog.select.call_args_list
        self.assertEqual(browse.args[1][1].labels, ('Pilot', 'Next show · Resume at 2:05'))
        self.assertEqual(browse.args[1][1].art['thumb'], '/art/pilot.jpg')
        self.assertEqual(action, call('Pilot', ['Resume', 'Media details']))
        request.assert_called_once_with('Player.Open', {'item': {'episodeid': 89}, 'options': {'resume': True}})

    def test_catalog_preserves_reference_and_uses_local_covers_and_portraits(self):
        movie = {'title': 'Premiere', 'year': 2024, 'art': {'poster': 'https://example.invalid/remote.jpg',
                                                            'thumb': '/local/thumb.jpg'},
                 'cast': [{'name': 'Actor', 'thumbnail': '/local/person.jpg'}]}
        show = {'title': 'A show', 'cast': [{'name': 'ACTOR', 'thumbnail': 'https://example.invalid/person.jpg'}]}
        with patch.object(self.canvas, '_rows', side_effect={'movie': [movie], 'tvshow': [show], 'episode': []}.__getitem__):
            (row, ref), = self.canvas.choices('movie')
            self.assertEqual(ref, {'kind': 'movie', 'title': 'Premiere', 'year': 2024})
            self.assertEqual((row.caption, row.preview.image), ('Premiere · 2024', '/local/thumb.jpg'))
            (row, ref), = self.canvas.choices('actor')
            self.assertEqual(ref, {'kind': 'actor', 'name': 'ACTOR'})
            self.assertEqual(row.preview.image, '/local/person.jpg')
        self.dialog.select.return_value = 0
        self.assertEqual(self.launcher.Services.choose('Actor', [row], 0), 0)
        self.assertEqual(self.dialog.select.call_args.args[1][0].art['thumb'], '/local/person.jpg')

    def test_collection_respects_display_bound_and_opens_only_the_selected_plot(self):
        matches = [('movie', {'title': 'Same', 'plot': 'First plot'}),
                   ('movie', {'title': 'Same', 'plot': 'Second plot', 'art': {'fanart': '/local/fan.jpg'}}),
                   ('movie', {'title': 'Same', 'plot': 'Outside bound'})]
        ref = {'kind': 'actor', 'name': 'Actor'}
        with patch.object(self.canvas, 'PICK_LIMIT', 2), patch.object(
                self.canvas, '_associated', return_value=[(*match, '') for match in matches]):
            self.dialog.select.side_effect = [2, -1, 1]
            self.assertEqual(self.canvas.open_item(ref, 'browse'), '')
            self.assertEqual(self.canvas.open_item(ref, 'browse'), '')
            self.dialog.textviewer.assert_not_called()
            self.assertEqual(self.canvas.open_item(ref, 'browse'), '')
        self.dialog.textviewer.assert_called_once_with('Same', 'Second plot')
        self.assertEqual(len(self.dialog.select.call_args.args[1]), 2)
        self.assertEqual(self.dialog.select.call_args.args[1][1].art['thumb'], '/local/fan.jpg')

    def test_resource_picker_preselects_and_labels_current_and_returns_actual_vfs_uri(self):
        addon = 'resource.images.second'
        prefix = f'resource://{addon}/'
        current = prefix + 'b.jpg'
        packs = [('Pack', 'resource.images.first'), ('Pack', addon)]
        images = [('Pack · a.png', prefix + 'a.png'), ('Pack · b.jpg', current)]
        with patch.object(self.resources, 'packs', return_value=packs), patch.object(
                self.resources, 'pack_art', side_effect=['', '/installed/fanart.png']), patch.object(
                self.resources, 'choices', return_value=images) as choices:
            self.dialog.select.side_effect = [1, 0]
            self.assertEqual(self.launcher.Services.pick_resource(current), prefix + 'a.png')
        pack, image = self.dialog.select.call_args_list
        self.assertEqual(pack.kwargs, {'useDetails': True, 'preselect': 1})
        self.assertEqual(pack.args[1][1].art['thumb'], '/installed/fanart.png')
        self.assertEqual(image.kwargs, {'useDetails': True, 'preselect': 1})
        self.assertEqual(image.args[1][1].labels, ('b.jpg', 'Pack · Current'))
        self.assertEqual(image.args[1][1].art['thumb'], current)
        choices.assert_called_once_with(addon)

    def test_resource_picker_cancel_and_repository_or_empty_pack_messages(self):
        addon = 'resource.images.only'
        image = f'resource://{addon}/image.png'
        with patch.object(self.resources, 'packs', return_value=[]) as packs, patch.object(
                self.resources, 'pack_art', return_value=''), patch.object(self.resources, 'choices') as choices:
            self.assertIsNone(self.launcher.Services.pick_resource())
            self.assertIn('Kodi Add-on repository', self.dialog.ok.call_args.args[1])
            self.dialog.select.assert_not_called()
            packs.return_value = [('Only pack', addon)]
            self.dialog.select.return_value = -1
            self.assertIsNone(self.launcher.Services.pick_resource(image))
            choices.assert_not_called()
            self.dialog.select.side_effect = [0, -1, 0]
            choices.return_value = [('Only pack · image.png', image)]
            self.assertIsNone(self.launcher.Services.pick_resource(image))
            choices.return_value = []
            self.assertIsNone(self.launcher.Services.pick_resource())
            self.dialog.ok.assert_called_with('Only pack', 'This pack has no supported image files.')

    def test_skin_icon_picker_filters_resource_packs_and_local_browse_is_native(self):
        addon = 'resource.images.skinicons.classicwhite'
        root = f'resource://{addon}/'
        packs = [{'addonid': 'resource.images.skinbackgrounds.titanium', 'name': 'Backdrop'},
                 {'addonid': addon, 'name': 'Classic White'}]
        vfs = self.resources.xbmcvfs
        vfs.listdir.return_value = ([], ['Movies.png'])
        with patch.object(self.resources, 'request', return_value={'addons': packs}), patch.object(
                self.resources, 'pack_art', return_value='') as pack_art:
            self.dialog.select.side_effect = [0, 0]
            self.assertEqual(self.launcher.Services.pick_resource(icons=True), root + 'Movies.png')
            pack_art.assert_called_once_with(addon)
        vfs.listdir.assert_called_once_with(root)
        self.assertEqual(self.dialog.select.call_args.args[1][0].art['thumb'], root + 'Movies.png')
        self.dialog.browseSingle.return_value = '/local/cover.png'
        self.assertEqual(self.launcher.Services.browse_image('Choose artwork'), '/local/cover.png')
        self.dialog.browseSingle.assert_called_once_with(2, 'Choose artwork', 'local', defaultt='special://profile/')
        self.dialog.browseSingle.return_value = 'special://profile/'
        self.assertEqual(self.launcher.Services.browse_image('Choose artwork'), '')

    def test_pack_metadata_uses_local_native_assets_and_falls_back_to_bounded_vfs(self):
        addon = 'resource.images.local'
        root = f'special://home/addons/{addon}'
        info = {'path': root, 'fanart': 'https://example.invalid/remote.jpg', 'icon': root + '/icon.png'}
        self.addon.return_value.getAddonInfo.side_effect = info.__getitem__
        vfs = self.resources.xbmcvfs
        vfs.exists.return_value = True
        self.assertEqual(self.resources.pack_art(addon), root + '/icon.png')
        self.addon.assert_called_once_with(addon)
        vfs.exists.assert_called_once_with(root + '/icon.png')
        vfs.listdir.assert_not_called()
        info['icon'] = root + '/../elsewhere.png'
        prefix = f'resource://{addon}/'
        vfs.listdir.side_effect = [(['Images'], ['notes.txt']), ([], ['cover.PNG'])]
        vfs.exists.reset_mock()
        self.assertEqual(self.resources.pack_art(addon), prefix + 'Images/cover.PNG')
        vfs.exists.assert_not_called()
        self.assertEqual(vfs.listdir.call_args_list, [call(prefix), call(prefix + 'Images/')])

    def test_resources_enumerate_only_installed_enabled_packs_and_bound_files_or_directories(self):
        addon = 'resource.images.local'
        prefix = f'resource://{addon}/'
        rpc = Mock(return_value={'addons': [{'addonid': addon, 'name': 'Local'}]})
        vfs = self.resources.xbmcvfs
        with patch.object(self.resources, 'request', rpc):
            self.assertEqual(self.resources.choices('resource.images.unlisted'), [])
            vfs.listdir.assert_not_called()
            # Kodi returns one VFS listing per call; traversal stays bounded even with no usable images.
            vfs.listdir.return_value = ([f'Dir{i}' for i in range(30)], ['notes.txt', 'subdir/outside.png'])
            with patch.object(self.resources, 'MAX_DIRECTORIES', 5):
                self.assertEqual(self.resources.choices(addon), [])
            self.assertEqual(vfs.listdir.call_count, 5)
            vfs.listdir.reset_mock()
            vfs.listdir.return_value = ([], [f'{i:03}.JPG' for i in range(200)])
            images = self.resources.choices(addon)
            self.assertEqual(len(images), self.resources.MAX_CHOICES)
            self.assertEqual(images[0], ('Local · 000.JPG', prefix + '000.JPG'))
            vfs.listdir.assert_called_once_with(prefix)
        rpc.assert_called_with('Addons.GetAddons', {'type': 'kodi.resource.images', 'enabled': True, 'installed': True,
                                                    'properties': ['name'], 'limits': {'start': 0, 'end': 32}})
