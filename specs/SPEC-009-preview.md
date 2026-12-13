# SPEC-009 — Prévias

- **Status:** Done
- **Fase:** 2
- **Depende de:** SPEC-001, SPEC-002
- **Pacotes afetados:** `src/texture_gen/core/preview/`

## Contexto
O Claude e o usuário avaliam a textura **vendo**. Uma imagem 16×16 é minúscula, então a prévia precisa ampliar sem
suavizar e mostrar a textura em contexto (repetida, no cubo, no inventário).

## Objetivo
Gerar uma **folha de prévia** única (um PNG) por textura, legível em qualquer visualizador e enviada como imagem pelo MCP.

## Escopo
- `upscale(img, factor)`: nearest, com fundo xadrez para mostrar a transparência.
- `tile_grid(img, n=3)`: n×n repetido, depois ampliado.
- `iso_cube(top, side, front=None)`: cubo isométrico com faces escurecidas como no jogo (topo 100%, esquerda ~80%, direita ~60%), desenhado com transformação afim + nearest.
- `inventory_slot(img)`: o item num slot cinza estilo inventário, ampliado.
- `pixel_grid_overlay(img, factor)`: grade fina + coordenadas nas bordas (0–15), para o Claude referenciar pixels num `patch`.
- `compose_sheet(...)`: combina os painéis numa folha com rótulos (fonte bitmap embutida, sem depender de fontes do sistema).
  - Item: `[ampliada + grade] [slot de inventário] [paleta usada]`
  - Bloco: `[face(s) ampliadas + grade] [tiling 3×3] [cubo isométrico] [paleta usada]`
- Tamanho máximo da folha: ~1024 px no lado maior (bom para leitura de imagem do Claude).

## Fora de escopo
- Prévia em 3D real/interativa.
- Escrever o PNG em disco (é da `infra`/SPEC-011) e decidir quais faces um bloco tem (resolução de faces é da SPEC-011).

## Interface
Tudo em `core/preview/` (puro: só NumPy; entrada e saída `RGBAImage`). As folhas e os painéis saem **opacos**.

```python
def upscale(img: RGBAImage, factor: int, *, checker: bool = True) -> RGBAImage
def tile_grid(img: RGBAImage, n: int = 3, factor: int = 1) -> RGBAImage
def iso_cube(top: RGBAImage, side: RGBAImage, front: RGBAImage | None = None,
             *, scale: int = 1) -> RGBAImage
def inventory_slot(img: RGBAImage, factor: int = 8) -> RGBAImage
def pixel_grid_overlay(img: RGBAImage, factor: int) -> RGBAImage
def palette_swatches(img: RGBAImage, palette: Palette | None = None) -> RGBAImage
def used_colors(img: RGBAImage, palette: Palette | None = None) -> list[Color]
def render_text(text: str, scale: int = 1, color=...) -> RGBAImage   # fonte bitmap 3×5

@dataclass(frozen=True)
class Panel:
    label: str
    image: RGBAImage

def compose_sheet(rows: Sequence[Sequence[Panel]]) -> RGBAImage
def item_sheet(img: RGBAImage, palette: Palette | None = None) -> RGBAImage
def block_sheet(faces: Mapping[Face, RGBAImage], palette: Palette | None = None) -> RGBAImage
```

## Regras e comportamento
- **Xadrez:** a casa do xadrez tem o tamanho de **um texel** (cinzas `#9c9c9c` / `#c6c6c6`). Pixels
  semitransparentes são misturados com a casa pelo alfa. Assim, cada bloco `factor×factor` tem cor única.
  `checker=False` usa só o cinza escuro como fundo.
- **`tile_grid`:** repete n×n e chama `upscale(…, factor)`.
- **`iso_cube`:** projeção 2:1 de pixel art. Passo de um texel: eixo horizontal `(±2s, +s)`, eixo vertical
  `(0, +2s)`. Para uma face de N px, o cubo ocupa `4·N·s × 4·N·s`. Cada pixel de saída é mapeado de volta à
  face e ao texel (affine inversa + nearest), sem antialiasing.
  - Face esquerda = `front` (ou `side` se `front` for `None`); face direita = `side`.
  - Escurecimento como o jogo faz: RGB multiplicado por 1.0 (topo), 0.8 (esquerda) e 0.6 (direita), em sRGB. É
    só exibição; não muda a textura.
  - Fora do cubo, fundo cinza escuro da folha. As três faces precisam ter o mesmo tamanho (`GenerationError` se não).
- **`inventory_slot`:** slot de `(N+2)` px (fundo `#8b8b8b`, borda de 1 px escura `#373737` em cima/esquerda e
  clara `#e8e8e8` embaixo/direita), item centralizado (transparência mostra o fundo do slot), ampliado por `factor`.
- **`pixel_grid_overlay`:** `upscale(img, factor)` com linhas de 1 px no início de cada célula (pixel clareado
  se escuro, escurecido se claro, para aparecer em qualquer cor; só com `factor ≥ 4`, senão as linhas cobririam
  a textura), mais margem em cima (x) e à esquerda (y) com os índices `0 … N−1`, centralizados na célula.
  - Escala do texto: 2 se o rótulo cabe na célula (largura e altura) com 1 px de folga, senão 1; se nem assim
    cabe, rotula só múltiplos de um passo (o 0 sempre).
  - Se dois rótulos de x vizinhos ficariam a menos de 4 px um do outro, eles alternam em duas linhas (pares em
    cima, ímpares embaixo).
- **`palette_swatches`:** as cores **usadas** na imagem (pixels opacos, alfa ≥ 128, como na SPEC-008), uma amostra
  de 16 px por cor com os 6 dígitos hex ao lado (sem o `#`, que na fonte 3×5 parece um `H`).
  - Ordem (`used_colors`): a da paleta (ramp por ramp, escuro → claro) quando ela é dada, depois as cores fora
    dela; sem paleta, por L em OKLab (empate pelo RGB).
  - Até 16 amostras por coluna; mais cores abrem colunas novas. No máximo 64 entradas: além disso, a última
    vira `+N` (cores não mostradas), para a folha caber em 1024 px.
  - Sem pixel opaco: painel com o texto `NONE`.
- **Fonte:** bitmap 3×5 embutida no código, com `0-9`, `A-Z`, espaço e `#×+-_().:/`. Minúsculas viram maiúsculas;
  caractere desconhecido gera `GenerationError`.
- **`compose_sheet`:** linhas de painéis com o rótulo acima de cada um, margens e espaçamentos fixos, fundo cinza
  escuro `#2b2b2b` (nada de preto puro). Se o lado maior passar de `MAX_SHEET_SIDE = 1024`, gera `GenerationError`:
  quem monta a folha escolhe os fatores.
- **Fatores (`item_sheet` / `block_sheet`)** escolhidos pelo tamanho N da textura, para caber em 1024 px:

  | Painel | 16 px | 32 px | 64 px |
  |---|---|---|---|
  | ampliada + grade (`256 // N`) | ×16 | ×8 | ×4 |
  | slot de inventário | ×8 | ×4 | ×2 |
  | tiling 3×3 (`240 // 3N`) | ×5 | ×2 | ×1 |
  | cubo (`256 // 4N`) | s=4 | s=2 | s=1 |

  - Item: uma linha `[ampliada + grade] [slot] [paleta]`.
  - Bloco: faces na ordem `all, top, bottom, side, front, back`, até 3 por linha; depois a linha
    `[tiling 3×3] [cubo] [paleta]`. Cubo: topo = `top` ou `all`; lados = `side` ou `all`; frente = `front`. O
    tiling usa a face `side` (ou `all`; senão a primeira). A paleta junta as cores de todas as faces.
- Determinismo: sem aleatoriedade; mesma entrada = mesmos bytes.

## Critérios de aceite
- [x] CA1 `upscale(img, 16)` de 16×16 → 256×256, cada bloco 16×16 de cor única (sem interpolação).
- [x] CA2 A folha de item e a de bloco são geradas com os painéis listados, e o lado maior ≤ 1024 px
  (16, 32 e 64 px; bloco com as 6 faces).
- [x] CA3 A grade de coordenadas marca 0 e 15 nas posições corretas.
- [x] CA4 O cubo isométrico mostra as três faces com as intensidades relativas especificadas (±2%).
- [x] CA5 Golden das folhas de um bloco de pedra sintético e de um item sintético, revisados visualmente.

## Testes
Unit + propriedade (Hypothesis: tamanho de saída do `upscale`/`tile_grid`) + golden.

## Notas
- 2026-12-13: lacunas resolvidas antes da implementação (aprovado pelo dev):
  - Interface e layout fechados acima (`Panel`, `item_sheet`, `block_sheet`, `palette_swatches`, fatores).
  - CA5: o gerador `stone` é da SPEC-005, que vem depois no MVP. O golden de bloco usa um bloco de pedra
    sintético (ruído periódico com o preset `vanilla_stone`). O golden com o `stone` real entra na SPEC-005.
  - Xadrez com casa de um texel, para o CA1 valer também em pixels transparentes.
  - Escurecimento do cubo em sRGB (multiplicação, como o jogo), não em OKLab: é só exibição.
  - "Paleta usada" = cores presentes na imagem, com hex, para o Claude citar cores num `patch`.
  - Dependência de SPEC-002 adicionada (ordenação por OKLab e `Palette`).
- 2026-12-13, revisão visual dos goldens (CA5) durante a implementação:
  - Os rótulos de x com dois dígitos ficavam colados (2 px entre `10` e `11`, lidos como "101112…"). Agora
    alternam em duas linhas quando o espaço é menor que 4 px.
  - O `#` da fonte 3×5 parecia um `H` (`H165A58`), então a paleta mostra só os dígitos.
  - Também durante a implementação: linhas da grade só com `factor ≥ 4`; limite de 64 amostras com `+N`; glifo
    `+` adicionado; `used_colors` exposto para testes e para a SPEC-011.
  - `pyproject.toml`: `allowed-confusables = ["×"]` no Ruff, porque o `×` é desenhado de propósito nos rótulos.
