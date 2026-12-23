"""
solver.py — Resolve o Problema de Corte Unidimensional por geração de colunas.

O método (ADR-0005) tem quatro etapas e para assim que prova o ótimo:

    1. Heurística First Fit Decreasing: produz um plano válido em milissegundos.
    2. Geração de colunas (Gilmore-Gomory): resolve a relaxação linear do modelo
       de padrões de corte e calcula um limite inferior para o número de barras.
    3. Modelo inteiro (CP-SAT) com os padrões gerados: procura um plano melhor.
    4. Se ainda houver diferença e a instância for pequena, enumera todos os
       padrões e resolve o modelo completo.

Um *padrão* diz quantas unidades de cada item saem de uma barra. O modelo é:

    Minimizar   Σ_p z_p                    (z_p = barras cortadas com o padrão p)
    Sujeito a   Σ_p a_ip · z_p >= d_i      para todo item i
                z_p inteiro >= 0

O status OPTIMAL só é usado quando barras utilizadas == limite inferior.
"""

import time
from collections import Counter
from collections.abc import Sequence

from ortools.linear_solver import pywraplp
from ortools.sat.python import cp_model

from src.schemas import BarraCorte, Item, ItemCortado, OptimizationResponse

# Um padrão é uma tupla: posição i = unidades do item i cortadas da barra.
Padrao = tuple[int, ...]

# Os duais do LP são reais. Eles viram inteiros para que o limite inferior seja
# calculado com aritmética exata, sem erro de arredondamento.
_ESCALA_DUAIS = 1_000_000

# Acima deste número de padrões, a enumeração completa deixa de valer a pena.
_MAX_PADROES_ENUMERADOS = 20_000


def limite_inferior_material(
    comprimento: int, comprimentos: Sequence[int], demandas: Sequence[int]
) -> int:
    """Menor número de barras que contém todo o material pedido (teto de Σ l_i·d_i / L)."""
    total = sum(c * d for c, d in zip(comprimentos, demandas))
    return -(-total // comprimento)


def first_fit_decreasing(
    comprimento: int, comprimentos: Sequence[int], demandas: Sequence[int]
) -> list[Padrao]:
    """Coloca cada peça, da maior para a menor, na primeira barra em que ela cabe."""
    ordem = sorted(range(len(comprimentos)), key=lambda i: -comprimentos[i])
    sobras: list[int] = []
    barras: list[list[int]] = []

    for i in ordem:
        restante = demandas[i]
        for j, sobra in enumerate(sobras):
            if restante == 0:
                break
            cabem = min(restante, sobra // comprimentos[i])
            barras[j][i] += cabem
            sobras[j] -= cabem * comprimentos[i]
            restante -= cabem
        while restante > 0:
            cabem = min(restante, comprimento // comprimentos[i])
            barra = [0] * len(comprimentos)
            barra[i] = cabem
            barras.append(barra)
            sobras.append(comprimento - cabem * comprimentos[i])
            restante -= cabem

    return [tuple(barra) for barra in barras]


def _precificar(
    comprimento: int,
    comprimentos: Sequence[int],
    demandas: Sequence[int],
    duais: Sequence[int],
    tempo: float,
) -> tuple[Padrao | None, int]:
    """Problema da mochila: acha o padrão de maior valor dual.

    Retorna o padrão e um limite superior para o valor de qualquer padrão.
    """
    modelo = cp_model.CpModel()
    a = [
        modelo.new_int_var(0, min(d, comprimento // c), "")
        for c, d in zip(comprimentos, demandas)
    ]
    modelo.add(sum(c * v for c, v in zip(comprimentos, a)) <= comprimento)
    modelo.maximize(sum(p * v for p, v in zip(duais, a)))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max(tempo, 0.01)
    solver.parameters.num_workers = 1
    status = solver.solve(modelo)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None, 0
    return tuple(solver.value(v) for v in a), round(solver.best_objective_bound)


def gerar_colunas(
    comprimento: int,
    comprimentos: Sequence[int],
    demandas: Sequence[int],
    iniciais: Sequence[Padrao],
    prazo: float,
) -> tuple[list[Padrao], int]:
    """Gera padrões úteis e um limite inferior válido para o número de barras.

    O limite vem da dualidade (limite de Farley): se nenhum padrão vale mais que V,
    são necessárias pelo menos Σ dual_i·d_i / V barras. Ele vale em qualquer
    iteração, mesmo que o prazo termine antes da convergência.
    """
    padroes = list(dict.fromkeys(iniciais))
    conhecidos = set(padroes)
    limite = limite_inferior_material(comprimento, comprimentos, demandas)

    lp = pywraplp.Solver.CreateSolver("GLOP")
    objetivo = lp.Objective()
    objetivo.SetMinimization()
    restricoes = [lp.Constraint(d, lp.infinity()) for d in demandas]

    def adicionar(padrao: Padrao) -> None:
        variavel = lp.NumVar(0, lp.infinity(), "")
        objetivo.SetCoefficient(variavel, 1)
        for restricao, unidades in zip(restricoes, padrao):
            if unidades:
                restricao.SetCoefficient(variavel, unidades)

    for padrao in padroes:
        adicionar(padrao)

    while time.perf_counter() < prazo:
        lp.SetTimeLimit(max(1, int((prazo - time.perf_counter()) * 1000)))
        if lp.Solve() != pywraplp.Solver.OPTIMAL:
            break
        duais = [max(0, int(r.dual_value() * _ESCALA_DUAIS)) for r in restricoes]
        novo, valor_maximo = _precificar(
            comprimento, comprimentos, demandas, duais, prazo - time.perf_counter()
        )
        if novo is None or valor_maximo <= 0:
            break
        valor_demanda = sum(p * d for p, d in zip(duais, demandas))
        limite = max(limite, -(-valor_demanda // valor_maximo))

        # Valor <= 1 significa custo reduzido >= 0: nenhum padrão melhora o LP.
        if valor_maximo <= _ESCALA_DUAIS or novo in conhecidos:
            break
        conhecidos.add(novo)
        padroes.append(novo)
        adicionar(novo)

    return padroes, limite


def enumerar_padroes(
    comprimento: int,
    comprimentos: Sequence[int],
    demandas: Sequence[int],
    maximo: int,
    prazo: float,
) -> list[Padrao] | None:
    """Lista todos os padrões maximais, ou None se passar do máximo ou do prazo."""
    m = len(comprimentos)
    ordem = sorted(range(m), key=lambda i: -comprimentos[i])
    atual = [0] * m
    padroes: list[Padrao] = []

    def visitar(posicao: int, sobra: int) -> bool:
        if time.perf_counter() > prazo:
            return False
        if posicao == m:
            maximal = all(
                atual[i] == demandas[i] or comprimentos[i] > sobra for i in range(m)
            )
            if maximal:
                padroes.append(tuple(atual))
            return len(padroes) <= maximo
        i = ordem[posicao]
        for unidades in range(min(demandas[i], sobra // comprimentos[i]), -1, -1):
            atual[i] = unidades
            if not visitar(posicao + 1, sobra - unidades * comprimentos[i]):
                return False
        atual[i] = 0
        return True

    return padroes if visitar(0, comprimento) else None


def resolver_mestre(
    padroes: Sequence[Padrao],
    demandas: Sequence[int],
    plano_inicial: Sequence[Padrao],
    limite: int,
    prazo: float,
) -> tuple[list[Padrao], int]:
    """Escolhe quantas barras cortar com cada padrão.

    Retorna o melhor plano e o limite inferior *deste conjunto de padrões*. Esse
    limite só vale para o problema completo se o conjunto tiver todos os padrões.
    """
    tempo = prazo - time.perf_counter()
    if tempo <= 0:
        return list(plano_inicial), limite

    modelo = cp_model.CpModel()
    z = [modelo.new_int_var(0, len(plano_inicial), "") for _ in padroes]
    for i, demanda in enumerate(demandas):
        modelo.add(sum(p[i] * v for p, v in zip(padroes, z) if p[i]) >= demanda)
    modelo.add(sum(z) >= limite)
    modelo.add(sum(z) <= len(plano_inicial))
    modelo.minimize(sum(z))

    usos = Counter(plano_inicial)
    for padrao, variavel in zip(padroes, z):
        modelo.add_hint(variavel, usos.get(padrao, 0))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = tempo
    solver.parameters.num_workers = 1  # Resultado reprodutível
    status = solver.solve(modelo)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return list(plano_inicial), limite

    plano = [p for p, v in zip(padroes, z) for _ in range(solver.value(v))]
    return plano, round(solver.best_objective_bound)


def _remover_excesso(plano: Sequence[Padrao], demandas: Sequence[int]) -> list[Padrao]:
    """Retira do plano as peças que passam da demanda. A peça retirada vira sobra."""
    excesso = [sum(p[i] for p in plano) - d for i, d in enumerate(demandas)]
    ajustado = []
    for padrao in plano:
        barra = list(padrao)
        for i, unidades in enumerate(barra):
            retirar = min(unidades, excesso[i])
            barra[i] -= retirar
            excesso[i] -= retirar
        if any(barra):
            ajustado.append(tuple(barra))
    return ajustado


def _calcular_plano(
    comprimento: int,
    comprimentos: Sequence[int],
    demandas: Sequence[int],
    prazo: float,
) -> tuple[list[Padrao], int]:
    """Executa as etapas do método e retorna o plano e o limite inferior provado."""
    plano = first_fit_decreasing(comprimento, comprimentos, demandas)
    limite = limite_inferior_material(comprimento, comprimentos, demandas)
    if len(plano) == limite:
        return plano, limite

    padroes, limite = gerar_colunas(comprimento, comprimentos, demandas, plano, prazo)
    if len(plano) > limite:
        plano, _ = resolver_mestre(padroes, demandas, plano, limite, prazo)
    if len(plano) == limite:
        return plano, limite

    todos = enumerar_padroes(
        comprimento, comprimentos, demandas, _MAX_PADROES_ENUMERADOS, prazo
    )
    if todos is not None:
        plano, limite_completo = resolver_mestre(todos, demandas, plano, limite, prazo)
        limite = max(limite, limite_completo)
    return plano, limite


def resolver_corte(
    comprimento_padrao: int,
    itens: list[Item],
    time_limit_seconds: float = 60,
) -> OptimizationResponse:
    """Resolve o Problema de Corte Unidimensional.

    Args:
        comprimento_padrao: Comprimento útil de cada barra padrão (mm).
        itens: Itens de demanda. Nenhum pode ser maior que a barra.
        time_limit_seconds: Tempo máximo de busca, em segundos.

    Returns:
        O plano de corte, com status OPTIMAL (ótimo provado) ou FEASIBLE
        (plano válido, sem prova de que é o melhor).
    """
    inicio = time.perf_counter()
    comprimentos = [item.comprimento for item in itens]
    demandas = [item.quantidade for item in itens]

    plano, limite = _calcular_plano(
        comprimento_padrao, comprimentos, demandas, inicio + time_limit_seconds
    )
    plano = _remover_excesso(plano, demandas)

    plano_corte = []
    for numero, padrao in enumerate(plano, start=1):
        usado = sum(c * u for c, u in zip(comprimentos, padrao))
        plano_corte.append(
            BarraCorte(
                barra_id=numero,
                itens_cortados=[
                    ItemCortado(item_id=item.id, quantidade=unidades)
                    for item, unidades in zip(itens, padrao)
                    if unidades
                ],
                comprimento_utilizado=usado,
                sobra=comprimento_padrao - usado,
            )
        )

    return OptimizationResponse(
        status_solver="OPTIMAL" if len(plano) == limite else "FEASIBLE",
        tempo_execucao_segundos=round(time.perf_counter() - inicio, 6),
        barras_utilizadas=len(plano),
        limite_inferior=limite,
        desperdicio_total_mm=sum(barra.sobra for barra in plano_corte),
        plano_corte=plano_corte,
    )
