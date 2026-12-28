"""Exercise language detection without consulting real user preferences or devices."""
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import install
import prism_locale as ui
from prism_live import preview_html


class LanguageTests(unittest.TestCase):
    def setUp(self):
        ui.system_language.cache_clear()
        self.addCleanup(ui.system_language.cache_clear)
        self.enterContext(patch.dict(os.environ, CODEX_PRISM_LANG="auto"))

    @patch("prism_locale.sys.platform", "darwin")
    @patch("prism_locale.subprocess.check_output", return_value='(\n    "zh-Hans-US",\n    "en-US"\n)')
    def test_macos_ui_language_wins_over_region(self, defaults):
        with patch.dict(os.environ, LANG="en_GB.UTF-8"):
            self.assertEqual(ui.language(), "zh")
            self.assertIn(b'<html lang="zh-CN">', preview_html())
            self.assertEqual(defaults.call_count, 1)
        defaults.return_value = '("fr-CA", "zh-CN")'
        ui.system_language.cache_clear()
        self.assertEqual(ui.language(), "en")

    @patch("prism_locale.sys.platform", "darwin")
    @patch("prism_locale.subprocess.check_output", side_effect=OSError())
    def test_fallback_and_manual_override(self, defaults):
        with patch.dict(os.environ, LC_ALL="zh_TW.UTF-8"):
            self.assertEqual(ui.language(), "zh")
            os.environ["CODEX_PRISM_LANG"] = "en"
            self.assertIn(b'<html lang="en">', preview_html())

    @patch("prism_locale.sys.platform", "win32")
    @patch("ctypes.windll", create=True)
    def test_windows_ui_language(self, dll):
        for lang_id, expected in [(0x804, "zh"), (0x404, "zh"), (0xc04, "zh"), (0x409, "en"), (0x411, "en")]:
            with self.subTest(lang=lang_id), patch.dict(os.environ, LANG="zh_CN"):
                ui.system_language.cache_clear()
                dll.kernel32.GetUserDefaultUILanguage.return_value = lang_id
                self.assertEqual(ui.language(), expected)

    @patch("prism_locale.sys.platform", "linux")
    def test_posix_locales(self):
        for values, expected in [({}, "en"), ({"LANG": "zh_HK.UTF-8"}, "zh"),
                                 ({"LANGUAGE": "zh_CN:en"}, "zh"),
                                 ({"LC_MESSAGES": "en", "LANG": "zh_CN"}, "en"),
                                 ({"LC_ALL": "C", "LC_MESSAGES": "zh_CN"}, "en")]:
            with self.subTest(values=values), patch.dict(os.environ, values, clear=True):
                ui.system_language.cache_clear()
                self.assertEqual(ui.language(), expected)

    def test_cli_languages_before_and_after_command(self):
        with tempfile.TemporaryDirectory() as root:
            for lang, caption in [("en", "Local time"), ("zh", "本地时间")]:
                for args in (["doctor", "--lang", lang], ["--lang", lang, "doctor"]):
                    output = subprocess.check_output([sys.executable, "-B", install.__file__, *args],
                                                     encoding="utf-8", env=dict(os.environ, CODEX_HOME=root,
                                                                        CLAUDECODE="0"))
                    self.assertIn(caption, output)
                    self.assertNotIn(root, output)
                    if lang == "en":
                        self.assertNotRegex(output, "[一-龥]")

    def test_confirmation_words_never_change(self):
        for lang, prompt in (("zh", "回车"), ("en", "Enter")):
            with patch.dict(os.environ, CODEX_PRISM_LANG=lang), patch("builtins.print"), \
                    patch("builtins.input", return_value="FLASH prism50") as answer:
                install.confirm("FLASH prism50", "warning")
                self.assertIn("FLASH prism50", answer.call_args.args[0])
                self.assertIn(prompt, answer.call_args.args[0])
                with self.assertRaises(RuntimeError):
                    install.confirm("RESTORE", "warning")

    def test_status_and_disable_only_need_runtime_on_windows_and_never_flash(self):
        for action in ("status", "disable"):
            with patch.object(sys, "argv", ["install.py", "autostart", action]), \
                    patch.dict(os.environ, CLAUDECODE="0"), patch("install.prepare") as prepare, \
                    patch("install.flash") as flash, patch("prism_autostart.manage", return_value=0) as manager:
                self.assertEqual(install.main(), 0)
                self.assertEqual(manager.call_args.args[0], action)
                if install.WINDOWS:
                    prepare.assert_called_once_with(False)
                else:
                    prepare.assert_not_called()
                flash.assert_not_called()
