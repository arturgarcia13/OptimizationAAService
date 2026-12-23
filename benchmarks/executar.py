"""
executar.py — Compara o solver atual com a primeira versão (Kantorovich).

Uso:
    python -m benchmarks.executar            # 10 s por instância
    python -m benchmarks.executar --tempo 30

Grava benchmarks/resultados.csv.
"""

import argparse
import csv
import time
from pathlib import Path

from benchmarks.instancias import gerar_instancia
from benchmarks.kantorovich import resolver_kantorovich
from src.schemas import Item
from src.solver import resolver_corte

TAMANHOS = [(5, 20), (8, 50), (10, 100), (15, 200), (20, 400)]
SEMENTES = (1, 2, 3)
SAIDA = Path(__file__).parent / "resultados.csv"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tempo", type=int, default=10, help="segundos por instância")
    tempo = parser.parse_args().tempo

    linhas = []
    for tipos, pecas in TAMANHOS:
        for semente in SEMENTES:
            comprimento, comprimentos, demandas = gerar_instancia(tipos, pecas, semente)

            inicio = time.perf_counter()
            status, barras = resolver_kantorovich(comprimento, comprimentos, demandas, tempo)
            tempo_antes = time.perf_counter() - inicio

            itens = [
                Item(id=str(i), comprimento=c, quantidade=d)
                for i, (c, d) in enumerate(zip(comprimentos, demandas))
            ]
            novo = resolver_corte(comprimento, itens, tempo)

            linhas.append(
                {
                    "tipos": tipos,
                    "pecas": pecas,
                    "semente": semente,
                    "limite_inferior": novo.limite_inferior,
                    "kantorovich_status": status,
                    "kantorovich_barras": barras or "",
                    "kantorovich_s": round(tempo_antes, 2),
                    "colunas_status": novo.status_solver,
                    "colunas_barras": novo.barras_utilizadas,
                    "colunas_s": round(novo.tempo_execucao_segundos, 2),
                }
            )
            print(linhas[-1], flush=True)

    with SAIDA.open("w", newline="", encoding="utf-8") as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=linhas[0].keys())
        escritor.writeheader()
        escritor.writerows(linhas)


if __name__ == "__main__":
    main()
