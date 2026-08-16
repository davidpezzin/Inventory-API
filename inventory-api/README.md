# Inventory API

API HTTP pequena para cadastro e ajuste de estoque. Foi escrita apenas com a biblioteca padrão do Python para deixar visíveis os fundamentos: rotas, códigos HTTP, validação e persistência atômica.

## Executar

```powershell
python inventory_api.py --data-file data/inventory.json
```

Em outro terminal:

```powershell
Invoke-RestMethod http://localhost:8000/products
Invoke-RestMethod http://localhost:8000/products -Method Post -ContentType 'application/json' -Body '{"sku":"CAM-001","name":"Camera","stock":3}'
Invoke-RestMethod http://localhost:8000/products/CAM-001/adjustments -Method Post -ContentType 'application/json' -Body '{"delta":-1}'
```

## Endpoints

| Método | Rota | Resultado |
| --- | --- | --- |
| `GET` | `/products` | Lista produtos em ordem de SKU |
| `POST` | `/products` | Cria produto com `sku`, `name`, `stock` |
| `POST` | `/products/{sku}/adjustments` | Ajusta estoque com `delta` |

## Qualidade

```powershell
python -m unittest discover -s tests -v
```

O arquivo de dados é substituído de maneira atômica, evitando uma gravação parcialmente concluída em caso de interrupção.
