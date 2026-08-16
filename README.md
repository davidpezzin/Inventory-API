# Inventory-API

API HTTP pequena para cadastro e ajuste de estoque. Foi escrita apenas com a biblioteca padrão do Python para deixar visíveis os fundamentos: rotas, códigos HTTP, validação e persistência atômica.

## Como executar

```bash
python inventory_api.py --host 127.0.0.1 --port 8000 --db inventory.json
```

## Rotas

- `POST /items`
  - Cria item
  - Body JSON: `{"sku": "SKU-1", "name": "Mouse", "quantity": 10}`
  - Respostas: `201`, `409`, `422`
- `GET /items`
  - Lista itens
  - Respostas: `200`
- `GET /items/{sku}`
  - Consulta item
  - Respostas: `200`, `404`
- `POST /items/{sku}/adjust`
  - Ajusta estoque com delta positivo/negativo
  - Body JSON: `{"delta": -2}`
  - Respostas: `200`, `404`, `422`

## Persistência atômica

Os dados são persistidos em JSON e gravados de forma atômica com escrita em arquivo temporário seguida de `os.replace`.

## Testes

```bash
python -m unittest discover -s tests -v
```
