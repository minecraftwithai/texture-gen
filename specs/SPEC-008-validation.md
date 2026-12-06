# SPEC-008 — Validação, métricas e hints

- **Status:** Todo
- **Fase:** 2
- **Depende de:** SPEC-001, SPEC-002
- **Pacotes afetados:** `src/texture_gen/core/validation/`

## Contexto
O Claude precisa de feedback **objetivo** além da prévia visual. O relatório diz o que está errado e **sugere o que mudar na spec**.

## Objetivo
Um conjunto de regras plugáveis (**Specification pattern**) que produzem `Metrics` e `Issue`s com `hint` acionável.

## Escopo
- `Rule` Protocol: `code: str`, `applies_to: set[TextureKind]`, `check(img, spec, ctx) -> list[Issue]`.
- `validate(img, spec, ctx) -> Report` executa as regras registradas.
- Métricas (`Metrics`):
  - `color_count`, `palette_compliance` (0–1)
  - `orphan_pixels`
  - `contrast` (faixa de L em OKLab)
  - `tiling_score` (0–1, comparando bordas opostas e a continuidade do ruído; só para blocos)
  - `coverage` (fração opaca; itens)
  - `components` (componentes conectados opacos; itens)
  - `symmetry` (horizontal/diagonal, informativa)
  - `silhouette_iou` (só modo referência: IoU entre a máscara reduzida e a máscara original reduzida por área)
- Regras iniciais:

| Código | Kind | Condição | Hint (exemplo) |
|---|---|---|---|
| `TOO_MANY_COLORS` | ambos | `color_count > max_colors` | "Reduce palette.max_colors or enable post.clamp" |
| `ORPHANS` | ambos | `orphan_pixels > 0` | "Enable post.remove_orphans" |
| `LOW_CONTRAST` | ambos | contraste < limiar | "Increase ramp contrast or steps" |
| `NOT_SEAMLESS` | bloco | `tiling_score < 0.9` | "Set post.tiling='seamless'" |
| `FRAGMENTED` | item | `components > 1` | "Try downscale.method='edge_aware'" |
| `TOO_SMALL` / `TOO_LARGE` | item | `coverage` fora de [0.15, 0.85] | "Adjust reference.crop padding" |
| `SILHOUETTE_LOSS` | item (ref) | `silhouette_iou < 0.75` | "Use edge_aware or simplify the reference" |
| `PURE_BLACK_OUTLINE` | item | contorno `#000000` | "Use outline='darken_base'" |

## Critérios de aceite
- [ ] CA1 Cada regra tem um teste positivo e um negativo com fixture sintética.
- [ ] CA2 `tiling_score` de ruído periódico ≥ 0.95 e de ruído não periódico ≤ 0.7.
- [ ] CA3 O `Report` serializa em JSON estável (chaves ordenadas), pronto para o Claude ler.
- [ ] CA4 Uma nova regra registrada com decorator entra no `validate` sem alterar outro código.
- [ ] CA5 Os limiares ficam centralizados em `validation/thresholds.py` e são documentados.

## Testes
Unit + propriedade.

## Notas
- 2026-12-06 (SPEC-007): o CA3 da SPEC-007 (`make_seamless`) usa uma métrica de tiling provisória definida nos
  testes dela. Ao implementar o `tiling_score`, troque a métrica provisória pela oficial e revalide aquele CA3.
