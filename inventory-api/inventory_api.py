"""API de inventário sem dependências externas, adequada a um projeto de portfólio."""

from __future__ import annotations

import argparse
import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any


class InventoryError(ValueError):
    pass


class DuplicateSkuError(InventoryError):
    pass


class ProductNotFoundError(InventoryError):
    pass


class InsufficientStockError(InventoryError):
    pass


class InventoryStore:
    def __init__(self, data_file: str | Path | None = None) -> None:
        self._data_file = Path(data_file) if data_file else None
        self._products: dict[str, dict[str, Any]] = {}
        if self._data_file and self._data_file.exists():
            saved = json.loads(self._data_file.read_text(encoding="utf-8"))
            for product in saved:
                self._products[product["sku"]] = product

    def list_products(self) -> list[dict[str, Any]]:
        return [self._products[sku].copy() for sku in sorted(self._products)]

    def create_product(self, sku: Any, name: Any, stock: Any) -> dict[str, Any]:
        if not isinstance(sku, str) or not sku.strip():
            raise InventoryError("sku must be a non-empty string")
        if not isinstance(name, str) or not name.strip():
            raise InventoryError("name must be a non-empty string")
        if isinstance(stock, bool) or not isinstance(stock, int) or stock < 0:
            raise InventoryError("stock must be a non-negative integer")
        sku = sku.strip().upper()
        if sku in self._products:
            raise DuplicateSkuError(f"SKU {sku} already exists")
        product = {"sku": sku, "name": name.strip(), "stock": stock}
        self._products[sku] = product
        self._persist()
        return product.copy()

    def adjust_stock(self, sku: str, delta: Any) -> dict[str, Any]:
        sku = sku.upper()
        if sku not in self._products:
            raise ProductNotFoundError(f"SKU {sku} was not found")
        if isinstance(delta, bool) or not isinstance(delta, int) or delta == 0:
            raise InventoryError("delta must be a non-zero integer")
        product = self._products[sku]
        if product["stock"] + delta < 0:
            raise InsufficientStockError("adjustment would make stock negative")
        product["stock"] += delta
        self._persist()
        return product.copy()

    def _persist(self) -> None:
        if self._data_file is None:
            return
        self._data_file.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._data_file.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.list_products(), indent=2), encoding="utf-8")
        temporary.replace(self._data_file)


class InventoryHandler(BaseHTTPRequestHandler):
    store: InventoryStore

    def do_GET(self) -> None:  # noqa: N802 (HTTP verb required by stdlib)
        if self.path != "/products":
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "route not found"})
            return
        self._send_json(HTTPStatus.OK, self.store.list_products())

    def do_POST(self) -> None:  # noqa: N802
        try:
            body = self._read_json()
            if self.path == "/products":
                product = self.store.create_product(body.get("sku"), body.get("name"), body.get("stock"))
                self._send_json(HTTPStatus.CREATED, product)
                return
            parts = self.path.strip("/").split("/")
            if len(parts) == 3 and parts[0] == "products" and parts[2] == "adjustments":
                product = self.store.adjust_stock(parts[1], body.get("delta"))
                self._send_json(HTTPStatus.OK, product)
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "route not found"})
        except InventoryError as error:
            self._send_json(HTTPStatus.UNPROCESSABLE_ENTITY, {"error": str(error)})
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "body must be valid JSON"})

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            raise json.JSONDecodeError("empty body", "", 0)
        payload = self.rfile.read(length).decode("utf-8")
        value = json.loads(payload)
        if not isinstance(value, dict):
            raise json.JSONDecodeError("JSON object required", payload, 0)
        return value

    def _send_json(self, status: HTTPStatus, body: Any) -> None:
        encoded = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def log_message(self, _format: str, *_args: Any) -> None:
        return  # Mantém a saída da demonstração limpa.


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the inventory API")
    parser.add_argument("--data-file", default="data/inventory.json")
    parser.add_argument("--port", default=8000, type=int)
    args = parser.parse_args()
    InventoryHandler.store = InventoryStore(args.data_file)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), InventoryHandler)
    print(f"Inventory API listening at http://127.0.0.1:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
