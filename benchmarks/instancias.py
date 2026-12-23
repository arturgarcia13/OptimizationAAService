"""instancias.py — Gera instâncias aleatórias e reproduzíveis para testes e benchmark."""

import random


def gerar_instancia(
    tipos: int, pecas: int, semente: int, comprimento: int = 6000
) -> tuple[int, list[int], list[int]]:
    """Sorteia comprimentos entre 7% e 50% da barra e distribui as peças entre os tipos."""
    sorteio = random.Random(semente)
    unidade = comprimento // 600
    faixa = range(40 * unidade, 300 * unidade, unidade)
    comprimentos = sorteio.sample(faixa, tipos)
    demandas = [1] * tipos
    for _ in range(pecas - tipos):
        demandas[sorteio.randrange(tipos)] += 1
    return comprimento, comprimentos, demandas
