import json
import tempfile
import threading
import unittest
from http import HTTPStatus
from http.client import HTTPConnection
from pathlib import Path

from inventory_api import InventoryStore, build_handler
from http.server import ThreadingHTTPServer


class InventoryStoreTests(unittest.TestCase):
    def test_register_and_adjust_persist_data(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "inventory.json"
            store = InventoryStore(str(db_path))

            created = store.register_item("ABC123", "Teclado", 10)
            self.assertEqual(created["quantity"], 10)

            updated = store.adjust_stock("ABC123", -3)
            self.assertEqual(updated["quantity"], 7)

            reloaded = InventoryStore(str(db_path))
            loaded = reloaded.get_item("ABC123")
            self.assertEqual(loaded["quantity"], 7)


class InventoryApiTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.temp_dir.name) / "inventory.json")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), build_handler(InventoryStore(self.db_path)))
        self.host, self.port = self.server.server_address

        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temp_dir.cleanup()

    def _request(self, method, path, payload=None):
        conn = HTTPConnection(self.host, self.port, timeout=3)
        body = None
        headers = {}
        if payload is not None:
            body = json.dumps(payload)
            headers["Content-Type"] = "application/json"
        conn.request(method, path, body=body, headers=headers)
        response = conn.getresponse()
        raw_data = response.read().decode("utf-8")
        conn.close()
        return response.status, json.loads(raw_data)

    def test_create_and_get_item(self):
        status, payload = self._request("POST", "/items", {"sku": "SKU-1", "name": "Mouse", "quantity": 2})
        self.assertEqual(status, HTTPStatus.CREATED)
        self.assertEqual(payload["sku"], "SKU-1")

        status, payload = self._request("GET", "/items/SKU-1")
        self.assertEqual(status, HTTPStatus.OK)
        self.assertEqual(payload["quantity"], 2)

    def test_duplicate_item_returns_conflict(self):
        self._request("POST", "/items", {"sku": "SKU-2", "name": "Monitor", "quantity": 1})

        status, payload = self._request("POST", "/items", {"sku": "SKU-2", "name": "Monitor", "quantity": 1})
        self.assertEqual(status, HTTPStatus.CONFLICT)
        self.assertIn("error", payload)

    def test_adjust_fails_when_stock_would_be_negative(self):
        self._request("POST", "/items", {"sku": "SKU-3", "name": "Notebook", "quantity": 1})

        status, payload = self._request("POST", "/items/SKU-3/adjust", {"delta": -2})
        self.assertEqual(status, HTTPStatus.UNPROCESSABLE_ENTITY)
        self.assertIn("error", payload)


if __name__ == "__main__":
    unittest.main()
