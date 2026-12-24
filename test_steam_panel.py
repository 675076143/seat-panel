from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch, Mock

import steam_panel as sp


class SteamTests(unittest.TestCase):
    def test_mask(self):
        self.assertTrue(sp.readable('user:1001:r--\nmask::r--\nother::---'))
        self.assertFalse(sp.readable('user:1001:r--\nmask::---\nother::r--'))
        self.assertFalse(sp.readable('user::rwx\ngroup::---\nother::---'))

    @patch.object(sp.os, 'getuid', return_value=1000)
    def test_repair_scope(self, uid):
        with TemporaryDirectory() as root:
            config = dict(owner_apps=root, apps=[dict(appid='1')])
            (Path(root)/'appmanifest_1.acf').symlink_to('/dev/null')
            with self.assertRaises(OSError):
                sp.repair(config,'1')
            for invalid in ['../1','2']:
                with self.assertRaises(ValueError):
                    sp.repair(config,invalid)

    @patch.object(sp.os, 'getuid', return_value=1000)
    @patch.object(sp, 'load_engine')
    @patch.object(sp.subprocess, 'run')
    def test_no_registration_while_running(self, run, engine, uid):
        engine.return_value.running.return_value=True
        with self.assertRaises(ValueError):
            sp.perform('share','')
        with self.assertRaises(ValueError):
            sp.perform('launch','')
        run.assert_not_called()

    @patch.object(sp.os, 'getuid', return_value=1000)
    def test_unreadable(self, uid):
        with TemporaryDirectory() as root, patch.object(sp,'RUNTIME', Path(root)):
            (Path(root)/'appmanifest_123.acf').touch()
            config = dict(owner_apps=root, apps=[dict(appid='123',name='Game')])
            with patch.object(sp, 'check_acl', return_value=False):
                row=sp.snapshot(config,Mock())['rows'][0]
                self.assertTrue(row['fix'])
                self.assertIn('无法读取',row['status'])
