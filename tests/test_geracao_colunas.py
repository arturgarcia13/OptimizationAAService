"""
test_geracao_colunas.py — Testes do método de geração de colunas (ADR-0005).

Gate: pytest tests/test_geracao_colunas.py -v
"""

import random
import time

import pytest
from pydantic import ValidationError

from benchmarks.instancias import gerar_instancia
from benchmarks.kantorovich import resolver_kantorovich
from src.schemas import MAX_PECAS, Item, OptimizationRequest
from src.solver import first_fit_decreasing, limite_inferior_material, resolver_corte


def _resolver(comprimento, comprimentos, demandas, tempo=10):
    itens = [
        Item(id=str(i), comprimento=c, quantidade=d)
        for i, (c, d) in enumerate(zip(comprimentos, demandas))
    ]
    return resolver_corte(comprimento, itens, time_limit_seconds=tempo)


def _pecas_cortadas(resultado, n_itens):
    cortadas = [0] * n_itens
    for barra in resultado.plano_corte:
        for corte in barra.itens_cortados:
            cortadas[int(corte.item_id)] += corte.quantidade
    return cortadas


def test_instancia_do_enunciado_usa_quatro_barras():
    """O enunciado informa a resposta: 4 barras e 3100 mm de sobra."""
    resultado = _resolver(3000, [1150, 800, 450], [3, 4, 5])
    assert resultado.status_solver == "OPTIMAL"
    assert resultado.barras_utilizadas == 4
    assert resultado.desperdicio_total_mm == 3100


def test_mesmo_resultado_do_modelo_exato():
    """Em instâncias pequenas, compara com o modelo de Kantorovich resolvido até o fim."""
    sorteio = random.Random(42)
    for _ in range(40):
        comprimento = sorteio.randint(10, 60)
        comprimentos = sorteio.sample(range(2, comprimento + 1), sorteio.randint(1, 5))
        demandas = [sorteio.randint(1, 3) for _ in comprimentos]

        status, barras = resolver_kantorovich(comprimento, comprimentos, demandas, 10)
        resultado = _resolver(comprimento, comprimentos, demandas)

        assert status == "OPTIMAL"
        assert resultado.barras_utilizadas == barras
        assert resultado.status_solver == "OPTIMAL"


def test_plano_corta_exatamente_a_demanda():
    comprimento, comprimentos, demandas = gerar_instancia(tipos=12, pecas=150, semente=3)
    resultado = _resolver(comprimento, comprimentos, demandas)

    assert _pecas_cortadas(resultado, len(demandas)) == demandas
    assert all(barra.sobra >= 0 for barra in resultado.plano_corte)


def test_400_pecas_resolvidas_ate_o_otimo():
    """Regressão: a primeira versão respondia INFEASIBLE para esta instância."""
    comprimento, comprimentos, demandas = gerar_instancia(tipos=20, pecas=400, semente=1)
    resultado = _resolver(comprimento, comprimentos, demandas)

    assert resultado.status_solver == "OPTIMAL"
    assert resultado.barras_utilizadas == resultado.limite_inferior == 118


def test_supera_a_heuristica():
    comprimento, comprimentos, demandas = gerar_instancia(tipos=20, pecas=400, semente=1)
    heuristica = first_fit_decreasing(comprimento, comprimentos, demandas)
    resultado = _resolver(comprimento, comprimentos, demandas)
    assert resultado.barras_utilizadas < len(heuristica)


def test_sem_tempo_retorna_plano_valido_sem_afirmar_que_e_otimo():
    comprimento, comprimentos, demandas = gerar_instancia(tipos=20, pecas=400, semente=1)
    resultado = _resolver(comprimento, comprimentos, demandas, tempo=0)

    assert resultado.status_solver == "FEASIBLE"
    assert resultado.barras_utilizadas > resultado.limite_inferior
    assert _pecas_cortadas(resultado, len(demandas)) == demandas


def test_respeita_o_tempo_limite():
    """Instância no tamanho máximo aceito pela API."""
    comprimento, comprimentos, demandas = gerar_instancia(
        tipos=100, pecas=MAX_PECAS, semente=1, comprimento=1_000_000
    )
    inicio = time.perf_counter()
    _resolver(comprimento, comprimentos, demandas, tempo=2)
    assert time.perf_counter() - inicio < 6


def test_limite_inferior_de_material():
    assert limite_inferior_material(3000, [1150, 800, 450], [3, 4, 5]) == 3


def test_ids_repetidos_sao_rejeitados():
    with pytest.raises(ValidationError, match="repetidos"):
        OptimizationRequest(
            comprimento_padrao=1000,
            itens=[
                {"id": "A", "comprimento": 500, "quantidade": 1},
                {"id": "A", "comprimento": 300, "quantidade": 1},
            ],
        )


def test_excesso_de_pecas_e_rejeitado():
    with pytest.raises(ValidationError, match="máximo por requisição"):
        OptimizationRequest(
            comprimento_padrao=1000,
            itens=[{"id": "A", "comprimento": 500, "quantidade": MAX_PECAS + 1}],
        )


@pytest.mark.parametrize(
    "comprimento, comprimentos, demandas, barras",
    [
        (74, [18, 21, 23, 24, 31, 40], [4, 2, 3, 3, 4, 3], 7),
        (40, [6, 7, 9, 11, 16, 18], [3, 2, 4, 3, 4, 4], 6),
    ],
)
def test_enumeracao_fecha_a_prova(comprimento, comprimentos, demandas, barras):
    """Nestes casos os padrões gerados não bastam: a etapa 4 encontra o ótimo."""
    resultado = _resolver(comprimento, comprimentos, demandas)
    assert resultado.status_solver == "OPTIMAL"
    assert resultado.barras_utilizadas == barras
