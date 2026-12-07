# SPEC-008 — Validação, métricas e hints

- **Status:** Done
- **Fase:** 2
- **Depende de:** SPEC-001, SPEC-002
- **Pacotes afetados:** `src/texture_gen/core/validation/`, `src/texture_gen/domain/report.py` (`Report.to_json`)

## Contexto
O Claude precisa de feedback **objetivo** além da prévia visual. O relatório diz o que está errado e **sugere o que mudar na spec**.

## Objetivo
Um conjunto de regras plugáveis (**Specification pattern**) que produzem `Metrics` e `Issue`s com `hint` acionável.

## Escopo
- `ValidationContext` (dataclass congelada): `kind`, `palette: Palette | None`, `max_colors: int | None`,
  `reference_mask: NDArray[bool] | None` (máscara da referência em resolução cheia), `expect_seamless: bool = True`,
  `allow_black_outline: bool = False`, `spec: TextureSpec | None`.
  - `ValidationContext.from_spec(spec, palette=None, reference_mask=None)`:
    - `max_colors = spec.post.max_colors`.
    - `expect_seamless = spec.post.tiling != "none"`.
    - `allow_black_outline = spec.post.outline == "single"` e `outline_color` com RGB `#000000`.
  - Sem spec (ex.: `validate_texture(caminho, kind)`), basta `ValidationContext(kind=...)`.
- `measure(img, ctx) -> Metrics`: calcula as métricas uma vez.
- `Rule` Protocol: `code: str`, `applies_to: frozenset[TextureKind]`, `check(img, metrics, ctx) -> list[Issue]`.
- `register_rule(code, applies_to)`: decorator que registra uma função `check` como regra. `list_rules()` lista as
  regras registradas.
- `validate(img, ctx) -> Report`: mede, roda as regras que se aplicam a `ctx.kind` e ordena as issues por
  severidade (error, warning, info) e depois por código. `Report.spec = ctx.spec`.
- `Report.to_json()` (domínio): JSON com chaves ordenadas, indentação 2 e floats arredondados em 4 casas.
- Métricas (`Metrics`). Pixel opaco: alfa ≥ 128. Ver a tabela abaixo.

| Métrica | Kind | Definição |
|---|---|---|
| `color_count` | ambos | cores RGB distintas entre os pixels opacos |
| `palette_compliance` | ambos | fração dos pixels opacos com RGB da paleta (`None` sem paleta; 1 se não há pixel opaco) |
| `orphan_pixels` | ambos | pixels opacos sem vizinho **8-conectado** da mesma cor: a diagonal conta, então contornos em escada não são órfãos (blocos com `expect_seamless`: bordas opostas são vizinhas) |
| `contrast` | ambos | `max(L) − min(L)` em OKLab dos pixels opacos (0 sem pixels opacos) |
| `tiling_score` | bloco | ver abaixo |
| `coverage` | item | fração opaca |
| `components` | item | componentes opacos **8-conectados** (uma diagonal de pixels conta como uma peça) |
| `symmetry` | item | máximo do IoU entre a silhueta e ela espelhada (esquerda-direita, ou na anti-diagonal se quadrada); `None` sem pixels opacos. Informativa |
| `silhouette_iou` | item (com `reference_mask`) | IoU entre a silhueta e a `reference_mask` reduzida por área ao tamanho da textura (célula opaca se ≥ 50% opaca); 1 se as duas são vazias |

- `tiling_score` (0–1):
  - Para cada eixo, `d(a, b)` é o ΔE_OK entre dois pixels: 0 se os dois são transparentes e 1 se só um é.
  - Para cada fronteira interna entre colunas (ou linhas) vizinhas, calcula a média de `d` ao longo dela. Na emenda,
    a média de `d` entre a última e a primeira coluna (ou linha).
  - `ref = média + TILING_SIGMAS (2) × desvio-padrão` das médias internas.
  - Score do eixo: 1 se `emenda ≤ ref`, senão `ref / emenda`. O `tiling_score` é o mínimo dos dois eixos.
  - Calibração (200 seeds, rampa de pedra):

    | Fixture | Média (16 px) | Média (32 px) |
    |---|---|---|
    | Ruído suave periódico | 0.99 (2–5% das seeds < 0.9) | 0.99 |
    | Ruído suave não periódico | 0.41 | 0.23 |

- Regras iniciais (limiares em `validation/thresholds.py`):

| Código | Kind | Severidade | Condição | Hint |
|---|---|---|---|---|
| `TOO_MANY_COLORS` | ambos | error | `color_count > max_colors` (só com `max_colors`) | "Reduce palette.max_colors or enable post.clamp" |
| `ORPHANS` | ambos | warning | `orphan_pixels > 0` | "Enable post.remove_orphans" |
| `LOW_CONTRAST` | ambos | warning | `contrast < 0.10` (com pixels opacos) | "Increase ramp contrast or steps" |
| `NOT_SEAMLESS` | bloco | error | `tiling_score < 0.9` e `expect_seamless` | "Set post.tiling='seamless'" |
| `FRAGMENTED` | item | warning | `components > 1` | "Try downscale.method='edge_aware'" |
| `TOO_SMALL` / `TOO_LARGE` | item | warning | `coverage` < 0.15 / > 0.85 | "Adjust reference.crop padding" |
| `SILHOUETTE_LOSS` | item (ref) | warning | `silhouette_iou < 0.75` | "Use edge_aware or simplify the reference" |
| `PURE_BLACK_OUTLINE` | item | warning | algum pixel da borda da silhueta é `#000000`, salvo `allow_black_outline` | "Use outline='darken_base'" |

A mensagem de cada issue traz os números medidos e o limiar.

## Critérios de aceite
- [x] CA1 Cada regra tem um teste positivo e um negativo com fixture sintética.
- [x] CA2 Na média de 20 seeds, o `tiling_score` de ruído periódico é ≥ 0.95 e o de ruído não periódico é ≤ 0.7.
- [x] CA3 O `Report` serializa em JSON estável (chaves ordenadas), pronto para o Claude ler.
- [x] CA4 Uma nova regra registrada com decorator entra no `validate` sem alterar outro código.
- [x] CA5 Os limiares ficam centralizados em `validation/thresholds.py` e são documentados.

## Testes
Unit + propriedade.

## Notas
- 2026-12-06 (SPEC-007): o CA3 da SPEC-007 (`make_seamless`) usava uma métrica de tiling provisória nos testes
  dela. Feito: os testes passaram a usar o `tiling_score` oficial, o CA3 foi revalidado e a métrica provisória foi
  removida.
- 2026-12-06: lacunas resolvidas antes da implementação (aprovado pelo dev):
  - `ValidationContext` no lugar da spec em `check`, para validar sem spec.
  - Métricas medidas uma vez e passadas às regras.
  - Fórmula do `tiling_score` calibrada.
  - CA2 sobre a média de 20 seeds: com 16 pares por emenda, a variância não permite separar seed a seed. No ruído
    periódico, 2–5% das seeds ficam abaixo de 0.9.
  - 8-conectividade em `components` e definição de `symmetry`.
  - Limiar de contraste 0.10: dois tons vizinhos de um preset diferem 0.06–0.09 em L.
  - Severidades, exceções de `NOT_SEAMLESS` e `PURE_BLACK_OUTLINE`, e `Report.to_json()`.
- 2026-12-06, durante a implementação (aprovado pelo dev): `orphan_pixels` passou de 4- para 8-conectado. Com
  4-conectividade, os 24 pixels do contorno em escada de uma gema normal contavam como órfãos, e quase todo item
  com contorno diagonal receberia `ORPHANS`. A descrição do campo em `Metrics` foi atualizada. O
  `remove_orphans` (SPEC-007) continua 4-conectado e elimina um superconjunto desses órfãos.
