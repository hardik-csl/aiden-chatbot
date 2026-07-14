import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from knowledge_upload import (
    SUPPORTED_EXTENSIONS,
    build_document_metadata,
    remove_document_file,
    validate_upload_file,
)


class KnowledgeUploadTests(unittest.TestCase):
    def test_supported_extensions_are_defined(self):
        self.assertIn('.pdf', SUPPORTED_EXTENSIONS)
        self.assertIn('.txt', SUPPORTED_EXTENSIONS)
        self.assertIn('.docx', SUPPORTED_EXTENSIONS)
        self.assertIn('.csv', SUPPORTED_EXTENSIONS)

    def test_valid_upload_file_is_accepted(self):
        metadata = validate_upload_file('Sales Brief.pdf', 'application/pdf')
        self.assertEqual(metadata['extension'], '.pdf')
        self.assertEqual(metadata['file_name'], 'Sales Brief.pdf')

    def test_invalid_upload_file_raises_value_error(self):
        with self.assertRaises(ValueError):
            validate_upload_file('notes.pptx', 'application/vnd.ms-powerpoint')

    def test_metadata_includes_upload_details(self):
        metadata = build_document_metadata(
            file_name='Policy.txt',
            mime_type='text/plain',
            file_size=2048,
            uploaded_by='Admin User',
            description='HR guidance',
        )

        self.assertEqual(metadata['file_name'], 'Policy.txt')
        self.assertEqual(metadata['mime_type'], 'text/plain')
        self.assertEqual(metadata['file_size'], 2048)
        self.assertEqual(metadata['uploaded_by'], 'Admin User')
        self.assertEqual(metadata['description'], 'HR guidance')

    def test_remove_document_file_deletes_existing_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target_path = Path(tmpdir) / 'example.txt'
            target_path.write_text('hello', encoding='utf-8')

            removed_path = remove_document_file('example.txt', storage_dir=tmpdir)

            self.assertFalse(target_path.exists())
            self.assertEqual(Path(removed_path).name, 'example.txt')


if __name__ == '__main__':
    unittest.main()
