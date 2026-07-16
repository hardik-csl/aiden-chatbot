import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import config


class ConfigTests(unittest.TestCase):
    def test_odoo_defaults_are_preserved_when_env_missing(self):
        os.environ.pop("ODOO_URL", None)
        os.environ.pop("ODOO_DB", None)
        os.environ.pop("ODOO_USER", None)
        os.environ.pop("ODOO_PASS", None)

        settings = config.get_odoo_connection_settings()

        self.assertEqual(settings["url"], "https://cslforce.com/")
        self.assertEqual(settings["db"], "cslforce_live")
        self.assertEqual(settings["user"], "ram@cloudsciencelabs.com")
        self.assertEqual(settings["password"], "Secure@089")

    def test_env_overrides_are_honored(self):
        os.environ["ODOO_URL"] = "https://example.test/"
        os.environ["ODOO_DB"] = "demo_db"
        os.environ["ODOO_USER"] = "demo@example.test"
        os.environ["ODOO_PASS"] = "demo-pass"

        settings = config.get_odoo_connection_settings()

        self.assertEqual(settings["url"], "https://example.test/")
        self.assertEqual(settings["db"], "demo_db")
        self.assertEqual(settings["user"], "demo@example.test")
        self.assertEqual(settings["password"], "demo-pass")

    def test_gemini_defaults_are_preserved_when_env_missing(self):
        os.environ.pop("GEMINI_API_KEY", None)
        os.environ.pop("GOOGLE_API_KEY", None)
        os.environ.pop("GEMINI_MODEL", None)

        settings = config.get_gemini_settings()

        self.assertIsNone(settings["api_key"])
        self.assertEqual(settings["model"], "gemini-2.5-flash")

    def test_gemini_env_overrides_are_honored(self):
        os.environ["GEMINI_API_KEY"] = "gemini-key"
        os.environ["GEMINI_MODEL"] = "gemini-2.5-flash"

        settings = config.get_gemini_settings()

        self.assertEqual(settings["api_key"], "gemini-key")
        self.assertEqual(settings["model"], "gemini-2.5-flash")


if __name__ == "__main__":
    unittest.main()
