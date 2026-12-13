# SPEC-005 — Geradores procedurais (blocos)

- **Status:** In progress (MVP entregue: registry, ruído, `stone` e `ore`; faltam os demais geradores)
- **Fase:** 3
- **Depende de:** SPEC-002 (testes usam SPEC-008 e SPEC-009)
- **Pacotes afetados:** `src/texture_gen/core/generators/`, `src/texture_gen/domain/generators.py` (modelos de parâmetros)

## Contexto
No modo **descrição**, o Claude não desenha: ele escolhe um gerador e os parâmetros a partir do pedido do usuário
("minério ciano em pedra", "tábua de madeira avermelhada"). Os geradores produzem texturas de bloco no estilo vanilla.

## Objetivo
Um registry de geradores determinísticos, cada um com parâmetros tipados e documentados (o Claude lê esses parâmetros pela tool `list_generators`).

## Escopo
- `registry.py`: decorator `@register_generator(name, params_model)`, `get_generator(name)`, `list_generators() -> list[GeneratorInfo]` (nome, descrição, schema dos parâmetros, exemplo).
- Protocol: `Generator.__call__(size: int, palette: Palette, params: BaseModel, rng: np.random.Generator) -> RGBAImage`.
- `noise.py`: value noise e fBm **tileáveis** (periódicos no tamanho da textura), Worley/cellular simples. Tudo em NumPy.
- Geradores (MVP marcado com ★):
  - ★ `stone`: fBm + manchas, 4 a 5 tons.
  - ★ `ore`: base (`stone`, `deepslate`, `netherrack`, ou outro gerador) + N clusters com formato orgânico, ramp do acento com highlight.
  - `dirt`, `sand`, `gravel`: variações de ruído granulado.
  - `planks`: tábuas horizontais com junções e veios.
  - `log_side` / `log_top`: casca vertical / anéis concêntricos.
  - `bricks`: grade deslocada com argamassa.
  - `metal_block`: placa com bisel e highlight.
  - `leaves`: ruído com transparência parcial (alfa binário).
- Saída já **seamless** (ruído periódico). O pós-processo apenas verifica.

## Fora de escopo
- Itens (SPEC-006), animação.
- Nesta entrega (MVP): os geradores sem ★. Eles entram depois, pelo mesmo registry, sem mudar o código existente.

## Interface
```python
# domain/generators.py (Pydantic: o core não pode importar pydantic, regra de arquitetura)
class StoneParams(DomainModel): ...
class OreParams(DomainModel): ...

# core/generators/registry.py
class Generator(Protocol):
    def __call__(self, size: int, palette: Palette, params: DomainModel,
                 rng: np.random.Generator) -> RGBAImage: ...

@dataclass(frozen=True)
class GeneratorInfo:
    name: str
    description: str            # 1ª linha da docstring do gerador
    params_schema: dict[str, Any]   # params_model.model_json_schema()
    example: dict[str, Any]     # params de exemplo, válidos no params_model

def register_generator(name: str, params_model: type[DomainModel],
                       example: dict[str, Any] | None = None) -> Callable[[G], G]
def get_generator(name: str) -> Generator                      # SpecError lista os nomes
def list_generators() -> list[GeneratorInfo]                   # ordenado por nome
def run_generator(name: str, size: int, palette: Palette, params: Mapping[str, Any],
                  rng: np.random.Generator) -> RGBAImage       # valida params → SpecError

# core/generators/noise.py (funções puras, periódicas em size×size)
def value_noise(size: int, cells: int, rng) -> NDArray[np.float64]       # [0, 1]
def fbm(size: int, cells: int, octaves: int, persistence: float, rng) -> NDArray[np.float64]
def worley(size: int, cells: int, rng) -> NDArray[np.float64]           # distância ao ponto mais próximo
def to_levels(values, weights) -> NDArray[np.intp]   # por quantis: fração exata de pixels por nível
```

## Regras e comportamento
- Os geradores usam **somente** cores da paleta recebida (índices do ramp), mapeando valores de ruído para os níveis do ramp.
- A distribuição de tons segue o vanilla: tom médio predominante e extremos raros (definir os pesos por gerador).
- Os parâmetros têm defaults bons, então `{"generator": "stone"}` sozinho já gera um resultado aceitável.
- **Ramps:** `palette.ramps[i]` vem na ordem do `resolve_palette` (preset, depois accents). Cada gerador escolhe
  o ramp por índice nos parâmetros (`ramp`, `accent_ramp`; negativos contam do fim). Índice fora da paleta gera
  `SpecError` com o número de ramps disponíveis.
- **Mapeamento por quantis (`to_levels`):** os valores do ruído são ordenados e cortados pelos pesos acumulados,
  então a fração de pixels por tom é exata (±1 px) e não depende do contraste do ruído. Empates são desfeitos
  pela posição do pixel (determinístico).
- **Ruído tileável:** a grade do value noise tem `cells` células por lado e índices módulo `cells`
  (interpolação smoothstep), então a textura é periódica em `size` para qualquer `cells` inteiro. fBm soma
  oitavas com `cells·2^k` (limitado a `size`) e peso `persistence^k`. Worley: um ponto por célula de uma grade
  `cells×cells`, distância toroidal.
- **`stone`** (`StoneParams`):

  | Parâmetro | Default | Faixa | Efeito |
  |---|---|---|---|
  | `ramp` | 0 | índice | ramp usado |
  | `tones` | `null` | 2–8 | tons usados; `null` = `min(5, len(ramp))`, escolhidos espaçados no ramp |
  | `scale` | 4 | 1–16 | células do ruído base por lado (relativo: o desenho acompanha o tamanho da textura) |
  | `octaves` | 3 | 1–5 | oitavas do fBm |
  | `roughness` | 0.5 | 0–1 | `persistence` do fBm |
  | `spots` | 0.35 | 0–1 | peso das manchas (Worley) somadas ao fBm |

  Pesos dos tons (escuro → claro), com 5 tons: `0.08, 0.22, 0.40, 0.22, 0.08`. Para outra quantidade, pesos de
  uma binomial normalizada (o meio sempre predomina).
- **`ore`** (`OreParams`):

  | Parâmetro | Default | Faixa | Efeito |
  |---|---|---|---|
  | `base` | `"stone"` | gerador registrado (≠ `ore`) | padrão do fundo; `deepslate`/`netherrack` vêm do preset da paleta |
  | `base_params` | `{}` | | parâmetros do gerador base |
  | `accent_ramp` | -1 | índice | ramp do minério (o último: o accent) |
  | `clusters` | 4 | 1–12 | quantidade de clusters |
  | `cluster_size` | `[2, 4]` | 1–8 | diâmetro aproximado mín./máx. em px (em 16 px; escala com o tamanho) |
  | `rim` | `true` | | sombra de 1 px no fundo, embaixo/à direita do cluster, no tom mais escuro do ramp base |

  - Cada cluster cresce a partir de um pixel aleatório, adicionando vizinhos 4-conectados livres até
    `round(π/4·d²)` px (`d` sorteado em `cluster_size`). O candidato é sorteado com peso (vizinhos no
    cluster)², para o cluster ficar compacto e não virar galhos finos. Tudo toroidal (atravessa a borda e
    continua seamless).
  - Clusters não encostam uns nos outros (nem na diagonal): um pixel só entra se nenhum vizinho 8-conectado é de
    outro cluster. Se não houver lugar, tenta outra semente; com 50 falhas, desiste daquele cluster.
  - Tom no cluster, com luz de cima/esquerda: tom médio do ramp; pixel sem vizinho do cluster em cima ou à
    esquerda → tom acima (highlight); sem vizinho embaixo ou à direita → tom abaixo. O topo-esquerda de cada
    cluster recebe o tom mais claro.
  - O ramp base vem de `base_params.ramp` (default 0). Paleta com um ramp só → `SpecError` ("add an accent").
  - O gerador base usa um `rng` filho (`rng.spawn(1)[0]`), então o fundo é estável.
- **Tamanhos:** `size` ≥ 8. Parâmetros em px valem para 16 px e escalam com `size / 16`.
- Parâmetros inválidos (Pydantic) viram `SpecError` com o nome do gerador e o campo.

## Critérios de aceite
- [x] CA1 Cada gerador retorna `(size, size, 4)` para size ∈ {16, 32, 64}.
- [x] CA2 Determinismo: mesma seed = mesmos bytes; seeds diferentes = imagens diferentes.
- [x] CA3 Todo gerador produz textura seamless: em 20 seeds, `tiling_score` médio ≥ 0.95 e ao menos 90% das
  seeds ≥ 0.9 (a métrica oscila seed a seed; ver SPEC-008).
- [x] CA4 Saída 100% dentro da paleta recebida.
- [x] CA5 `ore` com `clusters=4` gera de 3 a 5 componentes conectados da cor de acento (8-conectados,
  contando a emenda: a textura é toroidal).
- [x] CA6 `list_generators()` retorna o schema JSON de parâmetros e um exemplo válido para cada gerador.
- [x] CA7 Golden para `stone` e `ore` em 16×16, **revisado visualmente** pelo dev antes de versionar. Mais o
  golden da folha de prévia do `stone` real (pendência da SPEC-009).

## Testes
Unit + propriedade + golden. A calibração visual é feita com a prévia 3×3 da SPEC-009.

## Notas
- 2026-12-13: lacunas resolvidas antes da implementação (aprovado pelo dev):
  - Escopo desta entrega: registry, ruído, `stone` e `ore` (MVP). Os demais ficam para depois do MVP; a SPEC
    continua `In progress` até lá.
  - Modelos de parâmetros em `domain/generators.py`, porque o `core` não pode importar `pydantic`. O registry
    usa `DomainModel` (do domínio) como tipo.
  - `run_generator` valida os params e devolve `SpecError` legível, para o pipeline (SPEC-011) e o MCP.
  - Ramps escolhidos por índice; `ore` usa o último ramp (accent) por padrão.
  - `cluster_size` é diâmetro aproximado, como no exemplo do PLAN (`[2, 4]`).
  - CA3 sobre 20 seeds, pelo mesmo motivo do CA2 da SPEC-008.
  - CA5 conta componentes de forma toroidal.
  - `deepslate`/`netherrack` como base vêm do preset da paleta (mesmo padrão do `stone`), não de geradores novos.
- 2026-12-13, revisão visual durante a implementação: com vizinhos sorteados por igual, os clusters do `ore` saíam
  finos e ramificados (formatos de "T" e linhas), e quase todo pixel recebia highlight. O crescimento passou a
  pesar os candidatos por (vizinhos no cluster)². O `stone` ficou como especificado.
- Os geradores sem ★ continuam pendentes (pós-MVP). Quando entrarem, a SPEC vai para `Done`.
