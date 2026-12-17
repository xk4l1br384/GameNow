import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gamenow import steam_library
from gamenow.api import Api


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / 'steam'
        (self.root / 'steamapps').mkdir(parents=True)
        self.api = Api(config_path=Path(self.tmp.name) / 'config.json', start_threads=False)
        self.games = patch.object(self.api._steam_catalog, 'games', return_value=[{'appid': 12, 'name': 'Game'}])
        self.games.start()
        self.addCleanup(self.games.stop)
        self.path = patch('gamenow.win.steam_path', return_value=self.root)
        self.path.start()
        self.addCleanup(self.path.stop)

    def manifest(self, flags, done=0, total=0, folder='Game'):
        path = self.root / 'steamapps' / 'appmanifest_12.acf'
        path.write_text(f'"AppState" {{ "appid" "12" "name" "Game" "StateFlags" "{flags}" "installdir" "{folder}" "BytesDownloaded" "{done}" "BytesToDownload" "{total}" }}')

    def test_validation_and_duplicate_dispatch(self):
        with patch('gamenow.win.open_uri') as dispatch:
            for invalid in ('steam://install/12', '012', '13', '-1', '1/2', 12, '', '9' * 5000):
                self.assertFalse(self.api.steam_install(invalid)['ok'])
            self.assertTrue(self.api.steam_install('12')['ok'])
            self.assertFalse(self.api.steam_install('12')['ok'])
            dispatch.assert_called_once_with('steam://install/12')

    def test_observation_and_restart(self):
        self.manifest(2)
        self.assertEqual(steam_library.install_states(self.root)['12']['state'], 'queued')
        self.manifest(0x100, 50, 100)
        self.assertEqual(steam_library.install_states(self.root)['12'], {'state': 'downloading', 'percent': 50})
        self.manifest(0x100, 'bad', 100)
        self.assertEqual(steam_library.install_states(self.root)['12'], {'state': 'downloading'})
        with patch('gamenow.win.open_uri') as dispatch:
            other = Api(config_path=Path(self.tmp.name) / 'other.json', start_threads=False)
            with patch.object(other._steam_catalog, 'games', return_value=[{'appid': 12, 'name': 'Game'}]):
                self.assertEqual(other.steam_catalog_games()['items'][0]['installState'], 'downloading')
            dispatch.assert_not_called()
        self.manifest(0x100, 100, 100)
        self.assertEqual(steam_library.install_states(self.root)['12']['state'], 'finishing')
        self.manifest(4, 100, 100)
        self.assertEqual(steam_library.install_states(self.root)['12']['state'], 'finishing')
        (self.root / 'steamapps' / 'common' / 'Game').mkdir(parents=True)
        self.assertEqual(steam_library.install_states(self.root)['12']['state'], 'installed')
        self.manifest(4 | 0x20000)
        self.assertEqual(steam_library.install_states(self.root)['12']['state'], 'finishing')
        self.manifest(4)
        with patch('gamenow.win.open_uri') as dispatch:
            other = Api(config_path=Path(self.tmp.name) / 'other.json', start_threads=False)
            with patch.object(other._steam_catalog, 'games', return_value=[{'appid': 12, 'name': 'Game'}]):
                self.assertEqual(other.steam_catalog_games()['items'][0]['installState'], 'installed')
            dispatch.assert_not_called()

    def test_timeout_requires_explicit_retry(self):
        with patch('gamenow.win.open_uri') as dispatch, patch('gamenow.services.library.time.monotonic', return_value=100):
            self.assertTrue(self.api.steam_install('12')['ok'])
            self.assertEqual(self.api.steam_catalog_games()['items'][0]['installState'], 'sent')
        with patch('gamenow.win.open_uri') as dispatch, patch('gamenow.services.library.time.monotonic', return_value=131):
            self.assertEqual(self.api.steam_catalog_games()['items'][0]['installState'], 'retry')
            dispatch.assert_not_called()
            self.assertTrue(self.api.steam_install('12')['ok'])
            dispatch.assert_called_once()
