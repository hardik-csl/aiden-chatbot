import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from knowledge_upload import (
    SUPPORTED_EXTENSIONS,
    build_document_metadata,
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


if __name__ == '__main__':
    unittest.main()
