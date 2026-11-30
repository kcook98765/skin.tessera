"""Boundary checks with explicit Kodi doubles; no Kodi instance or stubs are executed."""

from collections import deque
from dataclasses import replace
from importlib import import_module
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ADDON = Path(__file__).resolve().parents[1] / 'script.tessera.layout'
sys.path.insert(0, str(ADDON))
from resources.lib.presets import FACTORY
from resources.lib.canvas import Book


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.foreground = 10000
        self.skin = 'skin.tessera'
        self.home = Mock()
        self.props = {'Tessera.ReturnKey': 'videos'}
        self.home.getProperty.side_effect = lambda name: self.props.get(name, '')
        self.home.setProperty.side_effect = self.props.__setitem__
        self.home.clearProperty.side_effect = lambda name: self.props.pop(name, None)
        self.gui = SimpleNamespace(WindowXML=object, Window=Mock(return_value=self.home),
                                   getCurrentWindowId=lambda: self.foreground)
        self.core = SimpleNamespace(getSkinDir=lambda: self.skin, executebuiltin=Mock(),
                                    Monitor=Mock(), getInfoLabel=Mock(return_value=''),
                                    getCondVisibility=Mock(return_value=False))
        addon = Mock()
        addon.getAddonInfo.side_effect = {'profile': 'special://profile/', 'path': 'special://home/addons/'}.get
        modules = patch.dict(sys.modules, xbmc=self.core, xbmcgui=self.gui,
                             xbmcaddon=SimpleNamespace(Addon=lambda: addon),
                             xbmcvfs=SimpleNamespace(exists=Mock(return_value=True),
                                                     translatePath=lambda p: str(ADDON) if 'addons' in p else str(ADDON/'profile')))
        modules.start()
        self.addCleanup(modules.stop)
        self.api = import_module('resources.lib.launcher')

    def entry(self, run, args):
        with patch.object(self.api, 'run_window', run), patch.object(sys, 'argv', ['default.py']+args):
            runpy.run_path(str(ADDON/'default.py'), run_name='__main__')

    def test_deferred_auto_requires_both_home_and_tessera_skin(self):
        run = Mock()
        for self.foreground, self.skin in [(10025, 'skin.tessera'), (10000, 'skin.estuary'), (10000, 'skin.mosaic')]:
            self.entry(run, ['auto'])
        run.assert_not_called()
        self.assertNotIn('TesseraActive', self.props)

    def test_manual_launch_restores_key_and_handoff_requires_expected_foreground(self):
        self.skin = 'skin.estuary'
        self.foreground = 10040
        def dispatch(action, wait):
            self.assertTrue(wait)
            self.assertEqual(action, 'ActivateWindow(Settings)')
            self.assertEqual(self.props['TesseraActive'], 'true')
            self.assertEqual(self.props['Tessera.ReturnKey'], 'settings')
        self.core.executebuiltin.side_effect = dispatch
        run = Mock(return_value='settings')
        self.entry(run, [])
        root, store, key, auto, startup_claimed = run.call_args.args
        self.assertEqual((root, store.default, key, auto, startup_claimed),
                         (str(ADDON), FACTORY, 'videos', False, False))
        self.assertNotIn('TesseraActive', self.props)
        self.core.executebuiltin.assert_called_once()
        def switched(*args):
            self.foreground = 10025
            return 'movies'
        self.entry(switched, [])
        self.core.executebuiltin.assert_called_once()

    def test_remote_select_and_pointer_click_each_deliver_one_activation(self):
        window = self.api.TesseraWindow()
        window.events = deque()
        for code, hit in [(2, None), (7, 300), (100, 301), (92, None)]:
            if hit:
                window.onClick(hit)
            window.onAction(SimpleNamespace(getId=lambda: code))
        self.assertEqual(list(window.events), [('direction', 'right'), ('select', None),
                                               ('pointer', 301), ('back', None)])

    def test_only_eligible_auto_home_claims_startup_and_returns_do_not_replay(self):
        token = self.api.STARTUP_TOKEN
        self.props[token] = 'pending'
        run = Mock()
        self.entry(run, [])
        self.assertFalse(run.call_args.args[-1])
        self.foreground = 10025
        self.entry(run, ['auto'])
        self.assertEqual(run.call_count, 1)
        self.assertEqual(self.props[token], 'pending')
        self.foreground = 10000
        self.entry(run, ['auto'])
        self.assertTrue(run.call_args.args[-1])
        self.assertEqual(self.props[token], 'spent')
        self.entry(run, ['auto'])
        self.assertFalse(run.call_args.args[-1])

    def test_playback_and_disable_each_spend_startup_without_showing_it(self):
        for condition in ('Player.HasMedia', 'Skin.HasSetting(Tessera.DisableStartupSplash)'):
            with self.subTest(condition=condition):
                self.props[self.api.STARTUP_TOKEN] = 'pending'
                self.core.getCondVisibility.side_effect = lambda query: condition in query
                run = Mock()
                self.entry(run, ['auto'])
                self.assertFalse(run.call_args.args[-1])
                self.core.getCondVisibility.side_effect = None
                self.entry(run, ['auto'])
                self.assertFalse(run.call_args.args[-1])

    def startup_pump(self, steps, *, reduced=False, asset=True, show_action=0):
        window = self.api.TesseraWindow()
        props = {}
        self.now = 0
        visible = lambda: self.api.STARTUP_OVERLAY in props

        def show():
            self.assertFalse(visible())
            self.now = 3  # Simulate XML loading taking longer than the visibility budget.
            self.foreground = 13000
            window.onAction(SimpleNamespace(getId=lambda: show_action))

        def set_property(key, value):
            if key == self.api.STARTUP_OVERLAY:
                self.assertEqual(self.foreground, 13000)
                self.now += 0.5  # The deadline must start after the property call completes.
                self.assigned_at = self.now
            props[key] = value

        window.setProperty = set_property
        window.clearProperty = lambda key: props.pop(key, None)
        window.getProperty = lambda key: props.get(key, '')
        window.show = show
        window.close = lambda: setattr(self, 'foreground', 10000)
        self.gui.Window.side_effect = lambda id_: self.home if id_ == 10000 else window
        self.api.xbmcvfs.exists.return_value = asset
        book = Book.from_grid(replace(FACTORY, reduced_motion=reduced))
        ui = Mock(done=False, scene=None, grid=SimpleNamespace(page=book.page))
        samples = []
        monitor = self.core.Monitor.return_value
        monitor.abortRequested.side_effect = [False] * (len(steps) + 1) + [True, True]
        steps = iter([*steps, lambda _: None])

        def wait(_):
            samples.append(visible())
            next(steps)(window)
            return False

        monitor.waitForAbort.side_effect = wait
        ui.handle.side_effect = lambda kind, value: self.assertFalse(visible())
        with patch.object(self.api, 'Launcher', return_value=ui), \
                patch.object(self.api, 'TesseraWindow', return_value=window), \
                patch.object(self.api, 'monotonic', side_effect=lambda: self.now):
            self.api.run_window(str(ADDON), Mock(), auto=True, startup_claimed=True)
        self.assertFalse(visible())
        return samples, ui.handle

    def test_startup_dismisses_before_delivering_first_navigation_action(self):
        for code, event in [(2, ('direction', 'right')), (7, ('select', None)), (92, ('back', None))]:
            with self.subTest(code=code):
                samples, handle = self.startup_pump([
                    lambda window: window.onAction(SimpleNamespace(getId=lambda: code))])
                self.assertEqual(samples, [True, False])
                handle.assert_called_once_with(*event)

    def test_unsolicited_mouse_motion_and_unhandled_actions_leave_splash_visible(self):
        samples, handle = self.startup_pump([
            lambda window: window.onAction(SimpleNamespace(getId=lambda: 107)),
            lambda window: window.onAction(SimpleNamespace(getId=lambda: 55)),
        ], show_action=107)
        self.assertEqual(samples, [True, True, True])
        handle.assert_not_called()

    def test_startup_deadline_starts_after_splash_is_assigned(self):
        samples, _ = self.startup_pump([
            lambda _: setattr(self, 'now', self.assigned_at + 1.19),
            lambda _: setattr(self, 'now', self.assigned_at + 1.2),
        ])
        self.assertEqual(samples, [True, True, False])

    def test_startup_does_not_reappear_after_playback_stops(self):
        samples, _ = self.startup_pump([
            lambda _: setattr(self.core.getCondVisibility, 'return_value', True),
            lambda _: setattr(self.core.getCondVisibility, 'return_value', False),
        ])
        self.assertEqual(samples, [True, False, False])

    def test_no_overlay_for_reduced_motion_missing_asset_or_input_during_show(self):
        for options in ({'reduced': True}, {'asset': False}, {'show_action': 2}):
            with self.subTest(options=options):
                samples, _ = self.startup_pump([], **options)
                self.assertEqual(samples, [False])

    def test_early_foreground_loss_does_not_send_previous_window(self):
        window = Mock()
        store = Mock()
        store.load.return_value = Book.from_grid(FACTORY), ''
        with patch.object(self.api, 'TesseraWindow', return_value=window):
            self.assertIsNone(self.api.run_window(str(ADDON), store, auto=True, startup_claimed=True))
        self.assertEqual(window.setProperty.call_count, 1)
        self.assertEqual(window.setProperty.call_args.args[0], 'Tessera.Launcher')
        window.close.assert_not_called()

    def test_optional_destinations_report_missing_provider_or_backend(self):
        with patch.object(self.api.kodi_content, 'request', return_value=None) as request:
            for key in ('weather', 'live-tv', 'recordings'):
                self.assertTrue(self.api.Services.unavailable(key))
            request.assert_called_once_with('PVR.GetRecordings', {'limits': {'start': 0, 'end': 1}})
        self.core.getInfoLabel.return_value = 'weather.provider'
        self.core.getCondVisibility.return_value = True
        with patch.object(self.api.kodi_content, 'request', return_value={'recordings': [{'recordingid': 1}]}):
            for key in ('weather', 'live-tv', 'recordings', 'movies'):
                self.assertEqual(self.api.Services.unavailable(key), '')

    def test_background_polling_is_scoped_to_visible_page_and_pauses_during_edits(self):
        book = Book.from_grid(FACTORY)
        store = Mock()
        store.load.return_value = book, ''
        services = Mock()
        services.rotate_background.side_effect = ('first.png', 'second.png')
        services.player_art.return_value = 'playing.png'
        ui = self.api.Launcher(Mock(), store, Path('.'), services)
        page = replace(book.page, background={'mode': 'rotating', 'rotation': 30, 'pack': 'sample'})
        self.assertEqual(ui.update_background(page, 20), 'first.png')
        self.assertEqual(ui.update_background(page, 49), 'first.png')
        ui.editing = True
        self.assertEqual(ui.update_background(page, 51), 'first.png')
        services.rotate_background.assert_called_once_with('sample', '')
        ui.editing = False
        self.assertEqual(ui.update_background(page, 51), 'second.png')
        self.assertEqual(ui.update_background(replace(page, background={'mode': 'now-playing'}), 52), 'playing.png')
        self.assertEqual(ui.update_background(book.page, 53), '')
        self.assertEqual(ui.background_due, float('inf'))
