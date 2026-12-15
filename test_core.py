import io
import unittest
from unittest.mock import patch
from urllib.error import URLError

from antygrafty import OllamaClient


class OllamaClientTests(unittest.TestCase):
    def test_defaults(self):
        client = OllamaClient()
        self.assertIn("11434", client.endpoint)
        self.assertTrue(client.model)

    def test_connection_error_is_clear(self):
        client = OllamaClient(endpoint="http://127.0.0.1:1", model="test")
        with patch("antygrafty.request.urlopen", side_effect=URLError("down")):
            with self.assertRaisesRegex(RuntimeError, "Cannot connect to Ollama"):
                client.chat([{"role": "user", "content": "hello"}])

    def test_streamed_chat_returns_and_emits_tokens(self):
        response = io.BytesIO(
            b'{"message":{"content":"Hello"}}\n'
            b'{"message":{"content":" there"}}\n'
        )
        tokens = []
        client = OllamaClient(endpoint="http://localhost:11434", model="test")
        with patch("antygrafty.request.urlopen", return_value=response):
            answer = client.chat([{"role": "user", "content": "hello"}], tokens.append)
        self.assertEqual(answer, "Hello there")
        self.assertEqual(tokens, ["Hello", " there"])


if __name__ == "__main__":
    unittest.main()
