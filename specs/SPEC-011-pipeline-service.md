# SPEC-011 — Pipeline e TextureService

- **Status:** Done (`describe+item` completa com a SPEC-006)
- **Fase:** 4
- **Depende de:** SPEC-003 a SPEC-009 (SPEC-006 para `describe+item`; SPEC-010 para `export`)
- **Pacotes afetados:** `src/texture_gen/pipeline/`, `src/texture_gen/application/`,
  `src/texture_gen/domain/` (`catalog.py`, `export.py`, `TextureSpec.seed`), `src/texture_gen/errors.py`,
  `src/texture_gen/core/generators/registry.py` (`GeneratorInfo` vai para o domínio)

## Contexto
Juntar as peças de forma que adicionar ou remover uma etapa seja trivial e que CLI e MCP compartilhem exatamente o mesmo comportamento.

## Objetivo
Pipeline de etapas (**Chain**), builder por tipo de spec e uma **Facade** (`TextureService`) com os casos de uso.

## Escopo
- `pipeline/context.py`: `PipelineContext` (dataclass congelada, atualizada com `dataclasses.replace`) com `spec`
  (resolvida), `rng`, `source: RGBAImage | None` (referência carregada e depois preparada), `reference_mask`
  (silhueta da referência preparada, só itens), `palette`, `faces: dict[Face, RGBAImage]`, `report`, `preview` e
  `timings: dict[str, float]`.
- `pipeline/stage.py`: Protocol `Stage { name: str; __call__(ctx) -> ctx }`.
- `pipeline/stages.py`: `LoadReference`, `Preprocess`, `ResolvePalette`, `Downscale`, `Generate`, `RasterizeShape`,
  `PostProcess`, `Validate`, `RenderPreview`.
- `pipeline/resolve.py`: `resolve_spec(spec) -> TextureSpec` troca os `auto` por valores concretos (ver Regras).
- `pipeline/builders.py`: `build_pipeline(spec, *, load_image: ImageLoader) -> Pipeline`, com seleção por `(mode, kind)`.
  O `load_image` é injetado pela `application` (o `pipeline` não importa `infra`):
  - `reference+item`: Load → Preprocess → ResolvePalette → Downscale → PostProcess → Validate → Preview
  - `reference+block`: Load → Preprocess → ResolvePalette → Downscale → PostProcess(seamless) → Validate → Preview
  - `describe+block`: ResolvePalette → Generate (por face) → PostProcess → Validate → Preview
  - `describe+item`: ResolvePalette → RasterizeShape → PostProcess → Validate → Preview. Até a SPEC-006,
    `RasterizeShape` lança `SpecError` ("item shapes are not available yet…").
- `pipeline/pipeline.py`: executa as etapas, mede o tempo de cada uma (`time.perf_counter`, guardado em
  `ctx.timings` e registrado no log) e envolve exceções num `GenerationError` com o nome da etapa (`stage`).
- `application/service.py` — `TextureService`:
  ```python
  class TextureService:
      def __init__(self, workdir: Path = Path("out"), exporter: Exporter | None = None) -> None: ...
      def generate(self, spec: TextureSpec) -> TextureResult: ...
      def patch(self, texture: Path, edits: list[PixelEdit], spec: TextureSpec | None = None) -> TextureResult: ...
      def validate(self, texture: Path, kind: TextureKind) -> Report: ...
      def export(self, result: TextureResult, export: ExportSpec) -> ExportResult: ...
      def schema(self) -> dict[str, Any]: ...
      def generators(self) -> list[GeneratorInfo]: ...
      def palettes(self) -> list[PaletteInfo]: ...
  ```
- `application/ports.py`: Protocol `Exporter { export(result, export) -> ExportResult }` (implementado na SPEC-010).
- `domain/export.py`: `ExportResult {created, updated, skipped: tuple[Path, ...]}` (contrato da SPEC-010).
- `domain/catalog.py`: `GeneratorInfo` (movido do `core`, agora Pydantic) e `PaletteInfo {name, ramps}`, para os
  adapters não dependerem de tipos do `core`.
- Workdir padrão: `./out/<name>/` com `<name>.png` (ou por face), `<name>_preview.png`, `<name>.report.json` e
  `<name>.spec.json` (spec resolvida, para reprodução).
- A `application` registra o `RembgRemover` (infra) no registry de removedores do `core` (pendência da SPEC-003).

## Fora de escopo
- Paralelismo e cache (otimizar só se o RNF04 falhar).
- Rasterizar formas de item (SPEC-006) e escrever os assets do mod (SPEC-010).
- Forçar `post.max_colors` (só é verificado pela regra `TOO_MANY_COLORS`).

## Regras e comportamento
- **Spec resolvida** (`resolve_spec`, idempotente; é o que vai para o report e o `.spec.json`):
  - `post.tiling`: `auto` → `seamless` (bloco) / `none` (item).
  - `post.outline`: `auto` → `darken_base` (item) / `none` (bloco).
  - `downscale.method`: `auto` → item: `edge_aware` (ou `mode` se `preserve_edges=false`); bloco: `box`.
    Método explícito ignora `preserve_edges`. Nome desconhecido → `SpecError` (lista os disponíveis).
  - `palette.max_colors`: com `extract=true` e valor nulo → item 6, bloco 8.
  - `reference.path` vira absoluto (o CA2 funciona de qualquer pasta).
  - `reference.crop` e `reference.background` continuam `auto` (o `prepare_reference` decide por `kind`).
- **Paleta**: `resolve_palette` (preset → accents → extraídas da referência preparada). Com `outline='single'`, o
  `outline_color` entra como um ramp de 1 cor (nota da SPEC-007).
- **Determinismo**: `rng = np.random.default_rng(spec.seed)`; `seed ≥ 0` (validação no domínio). Cada face de bloco
  usa um rng próprio derivado de `(seed, face)`, então adicionar uma face não muda as outras.
- **Pós-processamento**:
  - Item: `remove_orphans → outline → apply_light → clamp_palette` (`outline`/`clamp` conforme a `PostSpec`).
  - `reference+block`: `remove_orphans(wrap) → apply_light(wrap) → make_seamless("wrap_blend") → clamp_palette`
    (`wrap` e `make_seamless` só com `tiling='seamless'`).
  - `describe+block`: `remove_orphans(wrap) → clamp_palette`. Os geradores (SPEC-005) já saem seamless e
    sombreados; luz e `wrap_blend` por cima borrariam o resultado aprovado nos goldens.
  - `remove_orphans` e `clamp` respeitam `post.remove_orphans` e `post.clamp`.
- **Faces e arquivos**: cada face declarada em `faces` é gerada; `reference+block` gera só `all`. A face `all` vira
  `<name>.png` e as demais `<name>_<face>.png`. O report de bloco usa as métricas da face principal (`all`, senão
  `side`, senão a primeira) e junta as issues de todas as faces; com mais de uma face, a mensagem ganha o prefixo
  `face '<face>': `.
- **Prévia**: `item_sheet` ou `block_sheet` (SPEC-009) com a paleta resolvida.
- **`patch(texture, edits, spec=None)`**: aplica os edits no PNG e o sobrescreve; depois refaz a prévia, o report e o
  `.spec.json` da textura inteira (as outras faces são lidas do disco). Sem `spec`, lê o `<name>.spec.json` da pasta
  da textura; sem ele, `SpecError` pedindo a spec. A paleta é resolvida de novo a partir da spec.
- **`validate(texture, kind)`**: só lê e devolve o `Report` (sem paleta nem spec); não grava nada.
- **`export`**: sem exporter configurado → `ExportError`. O `generate` não exporta sozinho; quem exporta é o adapter.
- **Erros**: qualquer exceção numa etapa vira `GenerationError(stage=<nome>)` com a causa encadeada (`from exc`) e
  a mensagem da causa (que já é acionável) no texto.

## Critérios de aceite
- [x] CA1 As combinações `reference+item`, `reference+block` e `describe+block` geram resultado ponta a ponta
  (teste de integração com fixtures). `describe+item` lança erro claro até a SPEC-006 (e o CA passa a cobri-la).
- [x] CA2 Rodar `<name>.spec.json` de novo reproduz `<name>.png` byte a byte.
- [x] CA3 Erro numa etapa resulta em `GenerationError` com `stage` preenchido e a causa encadeada.
- [x] CA4 `patch` atualiza a textura, a prévia e o report; `validate` devolve o report de um PNG.
- [x] CA5 Bloco 16×16 com prévia em < 1 s (teste marcado `@pytest.mark.perf`, fora da suíte padrão).
- [x] CA6 Nenhum adapter precisa importar `core`/`pipeline` (o teste de arquitetura continua passando).

## Testes
Integração + determinismo + perf.

- `tests/unit/pipeline/`: `resolve_spec`, `Pipeline` (ordem, tempos, CA3), builders (lista de etapas por combinação,
  faces independentes, paleta, issues por face) e guardas das etapas.
- `tests/integration/test_service.py`: CA1, CA2 (as três combinações, relendo o `.spec.json` de outra pasta), CA4,
  catálogos, `export` e registro do rembg. `test_service_perf.py`: CA5 (`-m perf`).

## Notas
- 2026-12-13: lacunas resolvidas antes da implementação (aprovado pelo dev):
  - `describe+item` depende da SPEC-006 (`core/shapes` vazio): o builder já monta o pipeline e `RasterizeShape`
    lança `SpecError` até lá. CA1 ajustado.
  - `export` depende da SPEC-010: só o contrato (`Exporter` em `application/ports.py`, `ExportResult` no domínio).
  - `numpy` liberado em `pipeline` (rng e arrays no contexto); SPEC-000 e `RULES` atualizados.
  - `build_pipeline` recebe `load_image` injetado (o `pipeline` não importa `infra`).
  - Spec resolvida, pós-processamento por combinação, faces/arquivos, `patch`/`validate` e campos do contexto como
    descritos nas Regras. `index_maps` e `report_parts` saíram do contexto (nada os usaria).
  - `GenerationError` ganha `stage`; `TextureSpec.seed` ganha `ge=0`; `GeneratorInfo` vai para `domain/catalog.py`
    com o novo `PaletteInfo`; a `application` registra o `RembgRemover`.
  - Os `timings` ficam no contexto e no log, fora do `TextureResult`.
- 2026-12-13, implementação:
  - `application/layout.py` concentra os nomes dos arquivos (`TextureFiles`) e a busca do `.spec.json` de um PNG.
  - `build_review_pipeline` (paleta → validação → prévia) refaz a prévia e o report depois do `patch`.
  - O report em disco arredonda floats para 4 casas (`Report.to_json`, SPEC-008); os testes comparam o JSON.
  - Revisão visual das prévias (espada por referência, bloco por referência, minério por descrição): ok. O minério
    mantém o visual dos goldens da SPEC-005. Na espada sintética, o pomo some em 16 px (limite do downscale, SPEC-004).
  - Tempo medido (WSL, após o aquecimento): ~150 ms para o minério 16×16 com prévia; ~250 ms para o item por referência.
