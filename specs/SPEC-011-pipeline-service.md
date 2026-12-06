# SPEC-011 — Pipeline e TextureService

- **Status:** Todo
- **Fase:** 4
- **Depende de:** SPEC-003 a SPEC-009 (SPEC-010 opcional para `export`)
- **Pacotes afetados:** `src/texture_gen/pipeline/`, `src/texture_gen/application/`

## Contexto
Juntar as peças de forma que adicionar ou remover uma etapa seja trivial e que CLI e MCP compartilhem exatamente o mesmo comportamento.

## Objetivo
Pipeline de etapas (**Chain**), builder por tipo de spec e uma **Facade** (`TextureService`) com os casos de uso.

## Escopo
- `pipeline/context.py`: `PipelineContext` (dataclass) com `spec`, `rng`, `source: RGBAImage | None`, `faces: dict[Face, RGBAImage]`, `palette`, `index_maps`, `report_parts`, `timings`.
- `pipeline/stage.py`: Protocol `Stage { name: str; __call__(ctx) -> ctx }`.
- `pipeline/stages.py`: `LoadReference`, `Preprocess`, `ResolvePalette`, `Downscale`, `Generate`, `RasterizeShape`, `PostProcess`, `Validate`, `RenderPreview`.
- `pipeline/builders.py`: `build_pipeline(spec) -> Pipeline`, com seleção por `(mode, kind)`:
  - `reference+item`: Load → Preprocess → ResolvePalette → Downscale → PostProcess → Validate → Preview
  - `reference+block`: Load → Preprocess(crop) → ResolvePalette → Downscale → PostProcess(seamless) → Validate → Preview
  - `describe+block`: ResolvePalette → Generate (por face) → PostProcess → Validate → Preview
  - `describe+item`: ResolvePalette → RasterizeShape → PostProcess → Validate → Preview
- `pipeline/pipeline.py`: executa as etapas, mede o tempo de cada uma (`time.perf_counter`) e envolve exceções num `GenerationError` com o nome da etapa.
- `application/service.py` — `TextureService`:
  ```python
  class TextureService:
      def __init__(self, workdir: Path, exporter: Exporter | None = None) -> None: ...
      def generate(self, spec: TextureSpec) -> TextureResult: ...
      def patch(self, texture: Path, edits: list[PixelEdit], spec: TextureSpec | None = None) -> TextureResult: ...
      def validate(self, texture: Path, kind: TextureKind) -> Report: ...
      def export(self, result: TextureResult, export: ExportSpec) -> ExportResult: ...
      def schema(self) -> dict[str, Any]: ...
      def generators(self) -> list[GeneratorInfo]: ...
      def palettes(self) -> list[PaletteInfo]: ...
  ```
- Workdir padrão: `./out/<name>/` com `<name>.png` (ou por face), `<name>_preview.png`, `<name>.report.json` e `<name>.spec.json` (spec resolvida, para reprodução).

## Fora de escopo
- Paralelismo e cache (otimizar só se o RNF04 falhar).

## Critérios de aceite
- [ ] CA1 As 4 combinações `(mode, kind)` geram resultado ponta a ponta (teste de integração com fixtures).
- [ ] CA2 Rodar `<name>.spec.json` de novo reproduz `<name>.png` byte a byte.
- [ ] CA3 Erro numa etapa resulta em `GenerationError` com `stage` preenchido e a causa encadeada.
- [ ] CA4 `patch` + `validate` atualizam a prévia e o report.
- [ ] CA5 Bloco 16×16 com prévia em < 1 s (teste marcado `@pytest.mark.perf`, fora da suíte padrão).
- [ ] CA6 Nenhum adapter precisa importar `core`/`pipeline` (o teste de arquitetura continua passando).

## Testes
Integração + determinismo + perf.
