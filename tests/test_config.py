import os
import sys
import unittest
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import config


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self._original_root = config.ROOT_DIR
        self._env_snapshot = {
            "OPENAI_API_KEY": os.environ.get("OPENAI_API_KEY"),
            "GEMINI_API_KEY": os.environ.get("GEMINI_API_KEY"),
            "GOOGLE_API_KEY": os.environ.get("GOOGLE_API_KEY"),
        }

    def tearDown(self):
        config.ROOT_DIR = self._original_root
        for key, value in self._env_snapshot.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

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

    def test_bad_configured_openai_key_does_not_override_env_key(self):
        os.environ["OPENAI_API_KEY"] = "sk-env-valid"

        resolved = config.resolve_openai_api_key("k-proj-invalid")

        self.assertEqual(resolved, "sk-env-valid")

    def test_load_project_env_reads_both_repo_env_files(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            (tmp_path / "mentor_brain").mkdir()
            (tmp_path / "csl_aiden_voice").mkdir()
            (tmp_path / "mentor_brain" / ".env").write_text(
                "OPENAI_API_KEY=from-mentor\nGOOGLE_API_KEY=from-mentor-google\n",
                encoding="utf-8",
            )
            (tmp_path / "csl_aiden_voice" / ".env").write_text(
                "OPENAI_API_KEY=from-voice\nGEMINI_API_KEY=from-voice-gemini\n",
                encoding="utf-8",
            )

            for key in ("OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
                os.environ.pop(key, None)

            config.ROOT_DIR = tmp_path
            config.load_project_env()

            self.assertEqual(os.environ["OPENAI_API_KEY"], "from-mentor")
            self.assertEqual(os.environ["GOOGLE_API_KEY"], "from-mentor-google")
            self.assertEqual(os.environ["GEMINI_API_KEY"], "from-voice-gemini")


if __name__ == "__main__":
    unittest.main()
