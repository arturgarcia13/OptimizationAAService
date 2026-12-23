---
name: ADR-0005
description: Geração de colunas (Gilmore-Gomory) no lugar da formulação de Kantorovich
alwaysApply: false
---

# ADR-0005: Geração de colunas no lugar da formulação de Kantorovich

**Data:** 2026-12-23
**Status:** Aceito. Substitui a [ADR-0003](0003-ortools-kantorovich.md).

## Contexto

A formulação de Kantorovich cria uma variável para cada par (item, barra). As barras são
idênticas, então trocar duas barras de lugar gera outra solução com o mesmo custo. O solver
perde tempo com essas soluções equivalentes.

No benchmark, com 10 s por instância, a primeira versão provou o ótimo em 6 de 15 instâncias.
Nas três instâncias de 400 peças, ela não encontrou nenhum plano. A API respondia `INFEASIBLE`
nesses casos, mas todo pedido válido tem solução: cada peça cabe sozinha em uma barra.

## Decisão

Modelar por **padrões de corte**. Uma variável diz quantas barras usam cada padrão, e os
padrões são gerados sob demanda:

1. First Fit Decreasing cria um plano inicial.
2. A relaxação linear (GLOP) fornece os valores duais. Um problema da mochila (CP-SAT) procura
   um padrão que melhore o LP. O ciclo termina quando nenhum padrão melhora.
3. O CP-SAT escolhe quantidades inteiras dos padrões gerados.
4. Se o plano não alcança o limite inferior, e há até 20.000 padrões, o solver enumera todos
   e resolve o modelo completo.

O status `OPTIMAL` exige barras utilizadas iguais ao limite inferior.

## Alternativas consideradas

| Abordagem | Resultado |
|---|---|
| Kantorovich com plano inicial da heurística e limite inferior | Sempre retorna um plano, mas em geral não prova o ótimo acima de 100 peças em 5 s |
| Só First Fit Decreasing | Muito rápida, mas usou até 10 barras a mais que o ótimo nos testes |
| **Geração de colunas** | Provou o ótimo nas 15 instâncias do benchmark |

## Consequências

- **Positivas:** a API resolve pedidos maiores e nunca responde `INFEASIBLE` por falta de tempo.
- **Negativas:** o código é mais longo e exige conhecer dualidade.
- **Limitação:** o passo 3 usa só os padrões gerados. Sozinho, ele não prova o ótimo. Por isso a
  comparação com o limite inferior é obrigatória.
- **Limitação:** em pedidos muito grandes, o tempo pode acabar antes da prova. A resposta é
  `FEASIBLE`, e `limite_inferior` mostra a distância máxima até o ótimo.
