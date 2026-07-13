from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class SecurityGroupTests(unittest.TestCase):
    def test_security_groups_are_declared(self):
        security_xml = (ROOT / "security" / "ai_chat_security.xml").read_text(encoding="utf-8")
        self.assertIn("group_open_ai_employee", security_xml)
        self.assertIn("group_open_ai_admin", security_xml)

    def test_manifest_includes_knowledge_document_view(self):
        manifest = (ROOT / "__manifest__.py").read_text(encoding="utf-8")
        self.assertIn("views/knowledge_document_views.xml", manifest)


if __name__ == "__main__":
    unittest.main()
