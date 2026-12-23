"""
schemas.py — Validadores Pydantic de entrada e saída da API de Otimização.

Define os contratos JSON documentados em specs/0001-api-otimizacao/spec.md.
Todos os campos usam a linguagem ubíqua definida em specs/0001-api-otimizacao/domain.md.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

# Limites de tamanho: impedem que uma única requisição esgote a memória do servidor.
MAX_COMPRIMENTO_MM = 1_000_000
MAX_TIPOS_DE_ITEM = 100
MAX_PECAS = 5_000


# ---------------------------------------------------------------------------
# Modelos de ENTRADA
# ---------------------------------------------------------------------------


class Item(BaseModel):
    """
    Um item de demanda com comprimento e quantidade solicitada.
    """

    id: str = Field(
        ...,
        description="Identificador único do item de demanda",
        examples=["item_A"],
    )
    comprimento: int = Field(
        ...,
        gt=0,
        description="Comprimento necessário do item em milímetros (deve ser > 0)",
        examples=[1150],
    )
    quantidade: int = Field(
        ...,
        gt=0,
        description="Quantidade demandada do item (deve ser > 0)",
        examples=[3],
    )


class OptimizationRequest(BaseModel):
    """
    Payload de entrada para a rota POST /otimizar.
    """

    comprimento_padrao: int = Field(
        ...,
        gt=0,
        le=MAX_COMPRIMENTO_MM,
        description=(
            "Comprimento útil de cada barra padrão em estoque (em milímetros). "
            "Deve ser estritamente positivo."
        ),
        examples=[3000],
    )
    itens: list[Item] = Field(
        ...,
        min_length=1,
        max_length=MAX_TIPOS_DE_ITEM,
        description="Lista de itens de demanda a serem cortados. Deve ter pelo menos 1 item.",
        examples=[
            [
                {"id": "item_A", "comprimento": 1150, "quantidade": 3},
                {"id": "item_B", "comprimento": 800, "quantidade": 4},
                {"id": "item_C", "comprimento": 450, "quantidade": 5},
            ]
        ],
    )
    time_limit: int | None = Field(
        default=None,
        ge=1,
        le=120,
        description=(
            "Tempo máximo (em segundos) para o solver buscar a solução. "
            "Mínimo: 1s. Máximo: 120s. Padrão: 60s."
        ),
        examples=[60],
    )

    @model_validator(mode="after")
    def validar_comprimentos_dos_itens(self) -> OptimizationRequest:
        """
        Garante que nenhum item tenha comprimento maior que o comprimento padrão.
        """
        for item in self.itens:
            if item.comprimento > self.comprimento_padrao:
                raise ValueError(
                    f"O item '{item.id}' tem comprimento {item.comprimento} mm, "
                    f"que excede o comprimento padrão da barra ({self.comprimento_padrao} mm). "
                    "Nenhum item pode ser maior que a barra padrão."
                )
        return self

    @model_validator(mode="after")
    def validar_ids_e_total_de_pecas(self) -> OptimizationRequest:
        """
        Garante IDs únicos e um total de peças que o servidor consegue processar.
        """
        ids = [item.id for item in self.itens]
        repetidos = sorted({id_ for id_ in ids if ids.count(id_) > 1})
        if repetidos:
            raise ValueError(f"IDs de item repetidos: {', '.join(repetidos)}.")

        total = sum(item.quantidade for item in self.itens)
        if total > MAX_PECAS:
            raise ValueError(
                f"A soma das quantidades é {total}. O máximo por requisição é {MAX_PECAS}."
            )
        return self


# ---------------------------------------------------------------------------
# Modelos de SAÍDA
# ---------------------------------------------------------------------------


class ItemCortado(BaseModel):
    """Representa a quantidade de um item cortado em uma barra específica."""

    item_id: str = Field(..., description="Identificador do item de demanda cortado")
    quantidade: int = Field(..., description="Quantidade do item cortada nesta barra")


class BarraCorte(BaseModel):
    """Especificação de corte de uma única barra padrão."""

    barra_id: int = Field(..., description="Identificador sequencial da barra (começa em 1)")
    itens_cortados: list[ItemCortado] = Field(
        ..., description="Lista de itens e quantidades extraídas desta barra"
    )
    comprimento_utilizado: int = Field(
        ..., description="Soma dos comprimentos efetivamente cortados nesta barra (mm)"
    )
    sobra: int = Field(
        ..., description="Comprimento remanescente não utilizado nesta barra (mm)"
    )


class OptimizationResponse(BaseModel):
    """
    Resposta da rota POST /otimizar contendo o plano de corte.
    """

    status_solver: Literal["OPTIMAL", "FEASIBLE"] = Field(
        ...,
        description=(
            "OPTIMAL: o plano usa o menor número possível de barras, com prova. "
            "FEASIBLE: o plano é válido, mas o tempo acabou antes da prova."
        ),
        examples=["OPTIMAL"],
    )
    tempo_execucao_segundos: float = Field(
        ...,
        description="Tempo real gasto pelo solver para encontrar a solução (em segundos)",
        examples=[0.045],
    )
    barras_utilizadas: int = Field(
        ...,
        description="Número total de barras padrão utilizadas no plano de corte",
        examples=[4],
    )
    limite_inferior: int = Field(
        ...,
        description=(
            "Nenhum plano usa menos barras do que este valor. "
            "Se for igual a barras_utilizadas, o plano é ótimo."
        ),
        examples=[4],
    )
    desperdicio_total_mm: int = Field(
        ...,
        description="Soma das sobras de todas as barras utilizadas (em mm)",
        examples=[3100],
    )
    plano_corte: list[BarraCorte] = Field(
        ...,
        description="Especificação detalhada dos cortes para cada barra utilizada",
    )


# ---------------------------------------------------------------------------
# Modelos de ERRO e HEALTH
# ---------------------------------------------------------------------------


class HealthResponse(BaseModel):
    """Resposta do endpoint GET /health."""

    status: str = Field(default="ok", examples=["ok"])


class ErrorResponse(BaseModel):
    """Resposta genérica de erro (sem traceback exposto). Cobre: AC-12."""

    detail: str = Field(..., description="Mensagem de erro legível pelo cliente")
