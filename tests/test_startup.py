import logging
import os
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "app"))
import main
from config_store import DEFAULT_CONFIG, default_config_path


class StartupTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, LOCALAPPDATA=temp.name)
        env.start()
        self.addCleanup(env.stop)
        self.path = pathlib.Path(default_config_path())
        self.path.parent.mkdir(parents=True)

    def launch(self):
        with patch.object(main.tk, "Tk"), patch.object(main, "App") as app, \
             patch.object(main.messagebox, "showerror") as alert, \
             patch.object(logging, "basicConfig"), patch.object(logging, "exception"), \
             patch.object(main, "ctypes") as windows:
            windows.windll.kernel32.GetLastError.return_value = 0
            main.main()
            return app, alert

    def test_load_failure_never_creates_sender_or_autosave(self):
        for content in [b"{", b"[]", b'{"osc_port":0}', b"\xff"]:
            with self.subTest(content=content):
                self.path.write_bytes(content)
                app, alert = self.launch()
                app.assert_not_called()
                alert.assert_called_once()
                self.assertEqual(self.path.read_bytes(), content)

    def test_first_run_and_disabled_start(self):
        app, alert = self.launch()
        self.assertEqual(app.call_args.args[-1], DEFAULT_CONFIG)
        alert.assert_not_called()
        self.path.write_bytes(b'{"auto_start":false}')
        app, alert = self.launch()
        self.assertFalse(app.call_args.args[-1]["auto_start"])
        alert.assert_not_called()
