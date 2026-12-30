# SPEC-006 — Formas de item (modo descrição)

- **Status:** Superseded pela [SPEC-022](SPEC-022-free-drawing.md): nunca implementada
- **Fase:** 3
- **Depende de:** SPEC-002, SPEC-007
- **Pacotes afetados:** `src/texture_gen/core/shapes/`

## Contexto
Para itens sem referência, o Claude descreve a silhueta com **primitivas vetoriais** em coordenadas de 0 a 1 ("lâmina = polígono
de (0.2, 0.8) até (0.85, 0.15)"), e a ferramenta rasteriza, colore com ramps e aplica o estilo. É mais confiável do que o Claude escrever pixels.

## Objetivo
Um mini-DSL de formas em camadas, rasterizado sem antialiasing, com material (ramp) por camada e templates prontos para itens comuns.

## Escopo
- Primitivas: `polygon(points)`, `line(p1, p2, width)`, `ellipse(center, rx, ry)`, `rect(p1, p2)`, `pixels([[x,y],...])` (escape para ajuste fino).
- `Layer {primitive, material: ramp_ref, shading: flat|cylinder|bevel, z}`: as camadas são compostas por ordem de `z`.
- Rasterização em grade `size×size` com regra de cobertura do centro do pixel (sem AA).
- Shading por camada usando o ramp: `flat` (tom base), `cylinder` (gradiente perpendicular ao eixo principal), `bevel` (borda clara no topo/esquerda, escura embaixo/direita).
- Templates (`templates.py`): `sword`, `pickaxe`, `axe`, `shovel`, `hoe`, `ingot`, `gem`, `stick`, `potion`, `apple_like`, parametrizados por materiais (ex.: `head_material`, `handle_material`).
- `ShapeSpec` aceita `template` + overrides **ou** `layers` livres.

## Fora de escopo
- Armaduras e animação.

## Regras e comportamento
- Contorno e luz final vêm da SPEC-007 (reuso, sem duplicar lógica).
- Ferramentas seguem a convenção vanilla: diagonal do canto inferior esquerdo (cabo) ao superior direito (cabeça).

## Critérios de aceite
- [ ] CA1 Um `polygon` triangular rasteriza de forma idêntica entre execuções, e a área fica a ±1 px da área analítica.
- [ ] CA2 Cada template gera um sprite com exatamente 1 componente conectado não transparente (8-conectividade).
- [ ] CA3 Template `sword` com `head_material="iron"` usa só cores do ramp de ferro + madeira do cabo + contorno.
- [ ] CA4 `pixels` sobrescreve as camadas abaixo exatamente nas coordenadas dadas.
- [ ] CA5 Golden de `sword`, `pickaxe` e `ingot` em 16×16, revisado visualmente.

## Testes
Unit + golden.

## Notas
- As camadas livres (`layers`) foram absorvidas pela SPEC-018 (`mode='compose'`), com coordenadas em pixels e
  materiais vanilla. Esta SPEC fica com os templates (`sword`, `ingot`...), que podem ser escritos como specs `compose`.
- SPEC-011: o builder já monta `describe+item` (paleta → `RasterizeShape` → pós → validação → prévia). A etapa
  `RasterizeShape` (`pipeline/stages.py`) hoje lança `SpecError`; esta SPEC só precisa trocá-la pela rasterização e
  estender o CA1 da SPEC-011.
