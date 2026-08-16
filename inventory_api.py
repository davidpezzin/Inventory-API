#!/usr/bin/env python3
import argparse
import json
import os
import tempfile
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse


class ValidationError(ValueError):
    pass


class InventoryStore:
    def __init__(self, file_path: str):
        self.file_path = Path(file_path)
        self._lock = threading.Lock()
        self._items = self._load()

    def _load(self):
        if not self.file_path.exists():
            return {}
        with self.file_path.open("r", encoding="utf-8") as file:
            try:
                data = json.load(file)
            except json.JSONDecodeError:
                if self.file_path.stat().st_size == 0:
                    return {}
                raise ValidationError("Database content must be valid JSON")
        if not isinstance(data, dict):
            raise ValidationError("Database content must be a JSON object")
        return data

    def _persist(self):
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        file_descriptor, temp_path = tempfile.mkstemp(
            prefix=f".{self.file_path.name}.",
            dir=str(self.file_path.parent),
            text=True,
        )
        try:
            with os.fdopen(file_descriptor, "w", encoding="utf-8") as temp_file:
                json.dump(self._items, temp_file, ensure_ascii=False, sort_keys=True)
                temp_file.flush()
                os.fsync(temp_file.fileno())
            os.replace(temp_path, self.file_path)
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

    def list_items(self):
        with self._lock:
            return list(self._items.values())

    def get_item(self, sku: str):
        with self._lock:
            item = self._items.get(sku)
            return dict(item) if item else None

    def register_item(self, sku: str, name: str, quantity: int):
        if not isinstance(sku, str) or not sku.strip():
            raise ValidationError("Field 'sku' must be a non-empty string")
        if not isinstance(name, str) or not name.strip():
            raise ValidationError("Field 'name' must be a non-empty string")
        if not isinstance(quantity, int) or quantity < 0:
            raise ValidationError("Field 'quantity' must be an integer >= 0")

        with self._lock:
            if sku in self._items:
                raise KeyError("Item already exists")
            item = {"sku": sku, "name": name, "quantity": quantity}
            self._items[sku] = item
            self._persist()
            return dict(item)

    def adjust_stock(self, sku: str, delta: int):
        if not isinstance(delta, int):
            raise ValidationError("Field 'delta' must be an integer")

        with self._lock:
            if sku not in self._items:
                raise KeyError("Item not found")
            updated_quantity = self._items[sku]["quantity"] + delta
            if updated_quantity < 0:
                raise ValidationError("Insufficient stock for this adjustment")
            self._items[sku]["quantity"] = updated_quantity
            self._persist()
            return dict(self._items[sku])


def _read_json_body(handler: BaseHTTPRequestHandler):
    content_length = int(handler.headers.get("Content-Length", "0"))
    raw_body = handler.rfile.read(content_length)
    if not raw_body:
        return {}
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise ValidationError("Request body must be valid JSON") from exc
    if not isinstance(payload, dict):
        raise ValidationError("Request body must be a JSON object")
    return payload


def _send_json(handler: BaseHTTPRequestHandler, status: HTTPStatus, payload):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def build_handler(store: InventoryStore):
    class InventoryRequestHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = urlparse(self.path).path
            if path == "/items":
                _send_json(self, HTTPStatus.OK, {"items": store.list_items()})
                return

            if path.startswith("/items/"):
                sku = path[len("/items/") :]
                if not sku:
                    _send_json(self, HTTPStatus.NOT_FOUND, {"error": "Route not found"})
                    return
                item = store.get_item(sku)
                if not item:
                    _send_json(self, HTTPStatus.NOT_FOUND, {"error": "Item not found"})
                    return
                _send_json(self, HTTPStatus.OK, item)
                return

            _send_json(self, HTTPStatus.NOT_FOUND, {"error": "Route not found"})

        def do_POST(self):
            path = urlparse(self.path).path
            try:
                payload = _read_json_body(self)
            except ValidationError as exc:
                _send_json(self, HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

            if path == "/items":
                try:
                    item = store.register_item(
                        sku=payload.get("sku"),
                        name=payload.get("name"),
                        quantity=payload.get("quantity"),
                    )
                except ValidationError as exc:
                    _send_json(self, HTTPStatus.UNPROCESSABLE_ENTITY, {"error": str(exc)})
                    return
                except KeyError:
                    _send_json(self, HTTPStatus.CONFLICT, {"error": "Item already exists"})
                    return
                _send_json(self, HTTPStatus.CREATED, item)
                return

            if path.startswith("/items/") and path.endswith("/adjust"):
                sku = path[len("/items/") : -len("/adjust")].strip("/")
                if not sku:
                    _send_json(self, HTTPStatus.NOT_FOUND, {"error": "Route not found"})
                    return

                try:
                    item = store.adjust_stock(sku=sku, delta=payload.get("delta"))
                except ValidationError as exc:
                    _send_json(self, HTTPStatus.UNPROCESSABLE_ENTITY, {"error": str(exc)})
                    return
                except KeyError:
                    _send_json(self, HTTPStatus.NOT_FOUND, {"error": "Item not found"})
                    return
                _send_json(self, HTTPStatus.OK, item)
                return

            _send_json(self, HTTPStatus.NOT_FOUND, {"error": "Route not found"})

        def log_message(self, format, *args):
            return

    return InventoryRequestHandler


def run_server(host: str, port: int, db_path: str):
    store = InventoryStore(db_path)
    server = ThreadingHTTPServer((host, port), build_handler(store))
    print(f"Inventory API running on http://{host}:{port} (db: {db_path})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def parse_args():
    parser = argparse.ArgumentParser(description="Small HTTP inventory API")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", default="inventory.json")
    return parser.parse_args()


def main():
    args = parse_args()
    run_server(host=args.host, port=args.port, db_path=args.db)


if __name__ == "__main__":
    main()
