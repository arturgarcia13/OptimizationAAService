"""
kantorovich.py — Primeira versão do solver, mantida só para o benchmark.

Formulação de Kantorovich com uma variável por par (item, barra). A API não usa
este módulo. A ADR-0005 explica por que ele foi substituído.
"""

from collections.abc import Sequence

from ortools.sat.python import cp_model


def resolver_kantorovich(
    comprimento: int,
    comprimentos: Sequence[int],
    demandas: Sequence[int],
    time_limit_seconds: float,
) -> tuple[str, int]:
    """Retorna o status do CP-SAT e o número de barras (0 se não achou plano)."""
    barras = range(sum(demandas))
    itens = range(len(comprimentos))
    modelo = cp_model.CpModel()

    y = [modelo.new_bool_var("") for _ in barras]
    x = [[modelo.new_int_var(0, demandas[i], "") for _ in barras] for i in itens]

    for i in itens:
        modelo.add(sum(x[i]) >= demandas[i])
    for j in barras:
        usado = sum(comprimentos[i] * x[i][j] for i in itens)
        modelo.add(usado <= comprimento * y[j])
        for i in itens:
            modelo.add(x[i][j] <= demandas[i] * y[j])
        if j > 0:
            modelo.add(y[j] <= y[j - 1])
    modelo.minimize(sum(y))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_seconds
    solver.parameters.num_workers = 1
    status = solver.solve(modelo)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return solver.status_name(status), 0
    return solver.status_name(status), sum(solver.value(v) for v in y)
