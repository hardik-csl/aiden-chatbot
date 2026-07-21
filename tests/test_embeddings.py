import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mentor_brain.embeddings import get_embeddings


class EmbeddingTests(unittest.TestCase):
    def test_embeddings_are_fixed_size(self):
        embeddings = get_embeddings()

        query_vector = embeddings.embed_query("hello world")
        document_vectors = embeddings.embed_documents(["hello", "world"])

        self.assertEqual(len(query_vector), 384)
        self.assertEqual(len(document_vectors), 2)
        self.assertEqual(len(document_vectors[0]), 384)


if __name__ == "__main__":
    unittest.main()
