"""
gerar_figura.py — Desenha o plano de corte do enunciado para o README.

Uso (precisa de matplotlib, que não faz parte do requirements.txt):
    pip install matplotlib
    python -m scripts.gerar_figura
"""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from src.schemas import Item
from src.solver import resolver_corte

COMPRIMENTO = 3000
ITENS = [
    Item(id="A", comprimento=1150, quantidade=3),
    Item(id="B", comprimento=800, quantidade=4),
    Item(id="C", comprimento=450, quantidade=5),
]
CORES = {"A": ("#257de0", "white"), "B": ("#f47230", "#191919"), "C": ("#00b894", "#191919")}


def main() -> None:
    resultado = resolver_corte(COMPRIMENTO, ITENS, 10)
    comprimentos = {item.id: item.comprimento for item in ITENS}

    figura, eixo = plt.subplots(figsize=(10, 3.8), dpi=160)
    for barra in resultado.plano_corte:
        linha, x = barra.barra_id, 0
        for corte in barra.itens_cortados:
            fundo, texto = CORES[corte.item_id]
            for _ in range(corte.quantidade):
                largura = comprimentos[corte.item_id]
                eixo.barh(linha, largura - 12, left=x + 6, height=0.62, color=fundo)
                eixo.text(x + largura / 2, linha, f"{corte.item_id} · {largura}",
                          ha="center", va="center", color=texto, fontsize=10)
                x += largura
        if barra.sobra:
            eixo.barh(linha, barra.sobra - 12, left=x + 6, height=0.62,
                      color="#f4f4f4", edgecolor="#b5b5b5", linewidth=0.8)
        eixo.text(COMPRIMENTO + 40, linha, f"sobra {barra.sobra} mm",
                  va="center", color="#666666", fontsize=10)

    n = resultado.barras_utilizadas
    eixo.set_yticks(range(1, n + 1), [f"Barra {i}" for i in range(1, n + 1)])
    eixo.set_xlim(0, COMPRIMENTO)
    eixo.set_xticks(range(0, COMPRIMENTO + 1, 500))
    eixo.tick_params(length=0, colors="#666666")
    eixo.set_xlabel("mm", color="#666666")
    eixo.invert_yaxis()
    for lado in eixo.spines.values():
        lado.set_visible(False)
    eixo.set_title(f"12 peças em {n} barras de {COMPRIMENTO} mm: mínimo provado",
                   loc="left", color="#191919", fontsize=13, pad=12)
    figura.savefig("docs/img/plano-de-corte.png", bbox_inches="tight", facecolor="white")


if __name__ == "__main__":
    main()
