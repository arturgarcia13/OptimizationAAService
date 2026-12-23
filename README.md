---
name: README
description: Apresentação, resultados, instalação e uso da API de corte unidimensional.
alwaysApply: false
---

# API de Otimização de Corte Unidimensional

[![testes](https://github.com/arturgarcia13/OptimizationAAService/actions/workflows/testes.yml/badge.svg)](https://github.com/arturgarcia13/OptimizationAAService/actions/workflows/testes.yml)

API REST que calcula como cortar barras de aço, madeira ou alumínio com o menor número de
barras possível. A resposta diz se o plano é **ótimo com prova matemática**.

**Swagger:** [optimization-aa-service.onrender.com/docs](https://optimization-aa-service.onrender.com/docs)
(o plano gratuito do Render hiberna, e a primeira chamada pode levar cerca de 30 s)

![Plano de corte com 12 peças em 4 barras](docs/img/plano-de-corte.png)

*In English: a REST API that solves the 1D cutting stock problem with column generation
(Gilmore-Gomory), FastAPI and Google OR-Tools, and reports a proven lower bound.*

## O problema

Uma empresa tem barras de comprimento fixo e um pedido de peças menores. Cada barra a mais é
material perdido. O número de combinações cresce rápido, e testar todas não é viável.

## Resultados

A primeira versão usava a formulação de Kantorovich. A versão atual usa geração de colunas.
O benchmark compara as duas em 15 instâncias aleatórias, com 10 s para cada uma:

| Peças | Ótimo provado: Kantorovich | Ótimo provado: geração de colunas | Pior tempo da versão atual |
|------:|:---:|:---:|---:|
| 20  | 3 de 3 | 3 de 3 | < 0,01 s |
| 50  | 2 de 3 | 3 de 3 | 0,03 s |
| 100 | 1 de 3 | 3 de 3 | 0,03 s |
| 200 | 0 de 3 | 3 de 3 | 0,06 s |
| 400 | 0 de 3 (nenhum plano encontrado) | 3 de 3 | 0,11 s |

Os tempos são de uma máquina com 2 núcleos. Os dados estão em
[`benchmarks/resultados.csv`](benchmarks/resultados.csv). Para repetir:
`python -m benchmarks.executar`.

## Como funciona

```mermaid
flowchart LR
    A["Pedido"] --> B["Heurística FFD"]
    B --> C["Geração de colunas"]
    C --> D["Modelo inteiro CP-SAT"]
    D --> E{"Barras = limite inferior?"}
    E -->|sim| F["OPTIMAL"]
    E -->|não| G["Enumeração de padrões"]
    G --> H["OPTIMAL ou FEASIBLE"]
```

1. **First Fit Decreasing** monta um plano válido em milissegundos.
2. **Geração de colunas** cria padrões de corte úteis e calcula um limite inferior: nenhum
   plano usa menos barras que isso.
3. **CP-SAT** escolhe quantas barras cortar com cada padrão.
4. Se o plano não alcança o limite e a instância é pequena, o solver **enumera todos os padrões**.

O processo para assim que o plano alcança o limite inferior.

### Modelo matemático

Um padrão *p* corta *aᵢₚ* unidades do item *i* de uma barra de comprimento *L*. A variável *zₚ*
é o número de barras cortadas com o padrão *p*.

```
Minimizar   Σₚ zₚ
Sujeito a   Σₚ aᵢₚ · zₚ ≥ dᵢ     para todo item i
            zₚ inteiro ≥ 0

Padrão válido:  Σᵢ lᵢ · aᵢₚ ≤ L
```

A [ADR-0005](docs/architecture/adr/0005-geracao-de-colunas.md) explica a troca de método.

## Como executar

Requisito: Python 3.12.

```bash
git clone https://github.com/arturgarcia13/OptimizationAAService.git
cd OptimizationAAService
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # defina API_KEY no arquivo .env
uvicorn src.api:app --reload
```

A documentação interativa fica em `http://localhost:8000/docs`.

## Como usar

```bash
curl -X POST http://localhost:8000/otimizar \
  -H "Content-Type: application/json" \
  -H "X-API-Key: sua-chave-aqui" \
  -d '{
    "comprimento_padrao": 3000,
    "itens": [
      {"id": "item_A", "comprimento": 1150, "quantidade": 3},
      {"id": "item_B", "comprimento": 800,  "quantidade": 4},
      {"id": "item_C", "comprimento": 450,  "quantidade": 5}
    ]
  }'
```

Resposta (só a primeira das quatro barras aparece aqui):

```json
{
  "status_solver": "OPTIMAL",
  "tempo_execucao_segundos": 0.01,
  "barras_utilizadas": 4,
  "limite_inferior": 4,
  "desperdicio_total_mm": 3100,
  "plano_corte": [
    {
      "barra_id": 1,
      "itens_cortados": [
        {"item_id": "item_A", "quantidade": 2},
        {"item_id": "item_C", "quantidade": 1}
      ],
      "comprimento_utilizado": 2750,
      "sobra": 250
    }
  ]
}
```

| Rota | Chave | Função |
|---|---|---|
| `GET /health` | não | Informa se a API está no ar |
| `POST /otimizar` | sim | Calcula o plano de corte |

| Campo de entrada | Regra |
|---|---|
| `comprimento_padrao` | Inteiro de 1 a 1.000.000 mm |
| `itens` | De 1 a 100 itens, com `id` único |
| `itens[].comprimento` | Inteiro maior que 0, até o comprimento da barra |
| `itens[].quantidade` | Inteiro maior que 0. A soma de todos vai até 5.000 |
| `time_limit` | Opcional, de 1 a 120 s. O padrão é 60 s |

| Código | Significado |
|---|---|
| 200 | `OPTIMAL`: ótimo provado. `FEASIBLE`: plano válido, sem prova |
| 403 | Chave ausente ou inválida |
| 422 | Entrada inválida. O corpo indica o campo |
| 500 | Erro interno, sem detalhes técnicos na resposta |

## Testes

```bash
API_KEY=test-api-key-segura-12345 python -m pytest --cov=src
```

Um dos testes sorteia 40 instâncias pequenas e compara o resultado com um modelo exato
independente. A CI roda lint, testes e cobertura mínima de 80% em cada pull request.

## Estrutura

```
src/
  api.py          rotas FastAPI e tratamento de erros
  auth.py         verificação da chave de API
  config.py       variáveis de ambiente
  schemas.py      validação de entrada e saída
  solver.py       geração de colunas
benchmarks/       comparação com a primeira versão
tests/            testes do solver e da API
docs/             decisões de arquitetura e documentação técnica
```

## Deploy

O `render.yaml` configura o serviço no Render. Defina `API_KEY` no painel do Render, em
Environment. Cada push na `main` publica uma nova versão.

## Limitações

- Todas as barras têm o mesmo comprimento.
- O modelo não considera a espessura da serra. Para incluí-la, some a espessura ao comprimento
  de cada peça e ao comprimento da barra.
- Em pedidos com milhares de peças, o tempo pode acabar antes da prova. Compare
  `barras_utilizadas` com `limite_inferior` para saber a distância máxima até o ótimo.

## Origem

O projeto começou na disciplina Laboratório de Otimização, do curso de Ciência de Dados da
Universidade Federal do Ceará (2026.1). Licença [MIT](LICENSE).
