# SPEC-007 — Pós-processamento (regras de estilo Minecraft)

- **Status:** Todo
- **Fase:** 2
- **Depende de:** SPEC-002
- **Pacotes afetados:** `src/texture_gen/core/postprocess/`

## Contexto
Depois do downscale (ou da geração), a imagem precisa "parecer Minecraft": contorno coerente, luz consistente, sem
pixels soltos, paleta respeitada e, nos blocos, emenda perfeita.

## Objetivo
Operações puras e composáveis, cada uma ligada/desligada e parametrizada pela `PostSpec`.

## Escopo
- `remove_orphans(img, min_size=1)`: pixel isolado (sem vizinho 4-conectado da mesma cor) assume a cor majoritária dos vizinhos. Para alfa: remove pixels opacos isolados e fecha buracos de 1 px.
- `outline(img, mode)` (itens): `none` | `darken_base` (contorno = tom mais escuro do ramp do pixel vizinho interno) | `single` (uma cor dada). Contorno de 1 px na borda externa da silhueta, **dentro** do canvas.
- `apply_light(img, palette, direction)`: desloca 1 nível do ramp para cima nas bordas voltadas para a luz e 1 para baixo nas opostas (requer saber o ramp de cada pixel; usar um mapa de índices retornado pela quantização).
- `make_seamless(img, method)` (blocos): `wrap_blend` (corrige as bordas usando a vizinhança envolvida) ou `mirror_fix`. Com garantia de não introduzir cores fora da paleta.
- `clamp_palette(img, palette)`: reaplica a quantização como último passo.
- `apply_patch(img, pixels: list[PixelEdit])` em `core/patch.py`: edição pontual (x, y, cor ou `transparent`).

## Fora de escopo
- Métricas e julgamento de qualidade (SPEC-008).

## Regras e comportamento
- Ordem padrão (definida no builder da SPEC-011): `remove_orphans → outline → apply_light → make_seamless (bloco) → clamp_palette`.
- Toda operação preserva `(size, size, 4)` e o alfa binário.
- `outline` nunca usa preto puro, a não ser que `single="#000000"` seja pedido explicitamente.

## Critérios de aceite
- [ ] CA1 `remove_orphans` elimina 100% dos pixels isolados de uma fixture com ruído salt-and-pepper e não altera regiões ≥ 2 px.
- [ ] CA2 Depois de `outline("darken_base")`, todo pixel opaco adjacente ao transparente pertence ao conjunto de tons mais escuros.
- [ ] CA3 Depois de `make_seamless`, a métrica de tiling (SPEC-008) ≥ limiar em 20 seeds aleatórias de ruído.
- [ ] CA4 Depois do pipeline de pós-processamento, nenhuma cor fica fora da paleta (propriedade).
- [ ] CA5 `apply_patch` com coordenada fora do canvas gera `SpecError`.
- [ ] CA6 Operações idempotentes onde fizer sentido (`clamp_palette`, `remove_orphans` aplicado 2× = 1×).

## Testes
Unit + propriedade + golden antes/depois.
