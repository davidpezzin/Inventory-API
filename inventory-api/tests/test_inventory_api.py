import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from inventory_api import (
    DuplicateSkuError,
    InsufficientStockError,
    InventoryError,
    InventoryStore,
    ProductNotFoundError,
)


class InventoryStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_file = Path(self.temp_dir.name) / "inventory.json"
        self.store = InventoryStore(self.data_file)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_creates_and_persists_product(self) -> None:
        product = self.store.create_product("cam-001", " Camera ", 3)
        self.assertEqual({"sku": "CAM-001", "name": "Camera", "stock": 3}, product)
        self.assertEqual([product], json.loads(self.data_file.read_text(encoding="utf-8")))
        self.assertEqual([product], InventoryStore(self.data_file).list_products())

    def test_adjusts_stock_without_mutating_returned_copy(self) -> None:
        self.store.create_product("CAM-001", "Camera", 3)
        adjusted = self.store.adjust_stock("cam-001", -1)
        adjusted["stock"] = 999
        self.assertEqual(2, self.store.list_products()[0]["stock"])

    def test_rejects_duplicate_sku_and_negative_stock(self) -> None:
        self.store.create_product("CAM-001", "Camera", 1)
        with self.assertRaises(DuplicateSkuError):
            self.store.create_product("cam-001", "Other", 1)
        with self.assertRaises(InventoryError):
            self.store.create_product("CAM-002", "Other", -1)

    def test_prevents_stock_below_zero_and_unknown_products(self) -> None:
        self.store.create_product("CAM-001", "Camera", 1)
        with self.assertRaises(InsufficientStockError):
            self.store.adjust_stock("CAM-001", -2)
        with self.assertRaises(ProductNotFoundError):
            self.store.adjust_stock("OTHER", 1)
