# SPEC-009 — Prévias

- **Status:** Todo
- **Fase:** 2
- **Depende de:** SPEC-001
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

## Critérios de aceite
- [ ] CA1 `upscale(img, 16)` de 16×16 → 256×256, cada bloco 16×16 de cor única (sem interpolação).
- [ ] CA2 A folha de item e a de bloco são geradas com os painéis listados, e o lado maior ≤ 1024 px.
- [ ] CA3 A grade de coordenadas marca 0 e 15 nas posições corretas.
- [ ] CA4 O cubo isométrico mostra as três faces com as intensidades relativas especificadas (±2%).
- [ ] CA5 Golden das folhas de `stone` e de um item sintético.

## Testes
Unit + golden.
