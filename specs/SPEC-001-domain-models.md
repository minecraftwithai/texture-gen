# SPEC-001 — Modelos de domínio

- **Status:** Todo
- **Fase:** 1
- **Depende de:** SPEC-000
- **Pacotes afetados:** `src/texture_gen/domain/`

## Contexto
A `TextureSpec` é o contrato entre o Claude e a ferramenta. Ela precisa ser estrita (erros claros), autoexplicativa
(gera JSON Schema com descrições) e ter defaults bons, para que uma spec mínima já funcione.

## Objetivo
Modelos Pydantic v2 imutáveis para spec, cor, paleta e relatório, com o JSON Schema exportável.

## Escopo
- `domain/types.py`: `RGBAImage = NDArray[np.uint8]`, enums `TextureKind {item, block}`, `Mode {describe, reference}`,
  `Face {all, top, bottom, side, front, back}`, `LightDirection {top_left, top, left}`, `Severity {info, warning, error}`.
- `domain/color.py`: `Color` (hex `#RRGGBB`/`#RRGGBBAA`, `.rgba`, `.to_hex()`), `RampSpec {base, steps, hue_shift}`, `PaletteSpec`.
- `domain/spec.py`: `TextureSpec` e os sub-modelos `ReferenceSpec`, `DownscaleSpec`, `FaceSpec {generator, params}`,
  `ShapeSpec`, `PostSpec`, `ExportSpec`.
- `domain/report.py`: `Metrics`, `Issue {severity, code, message, hint}`, `Report`, `TextureResult {texture_paths, preview_paths, report}`.
- `TextureSpec.json_schema()`: schema com `description` em todos os campos (em inglês, conciso, porque o Claude lê).

## Fora de escopo
- Lógica de cor (SPEC-002). Aqui `Color` só faz parse, validação e formatação.

## Interface
```python
class TextureSpec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    name: str                       # snake_case, regex ^[a-z0-9_]+$
    kind: TextureKind
    size: Literal[16, 32, 64] = 16
    seed: int = 0
    mode: Mode
    reference: ReferenceSpec | None = None
    downscale: DownscaleSpec = DownscaleSpec()
    palette: PaletteSpec = PaletteSpec()
    faces: dict[Face, FaceSpec] = {}   # bloco, modo describe
    shape: ShapeSpec | None = None     # item, modo describe
    post: PostSpec = PostSpec()
    export: ExportSpec | None = None

    @classmethod
    def json_schema(cls) -> dict[str, Any]: ...
```

## Regras e comportamento
- `mode=reference` ⇒ `reference` obrigatório.
- `mode=describe` + `kind=block` ⇒ `faces` com pelo menos uma face (`all` ou combinação que cubra `top`/`side`).
- `mode=describe` + `kind=item` ⇒ `shape` obrigatório.
- `faces` com `all` **e** outra face ⇒ a face específica sobrescreve `all` (documentar no schema).
- Mensagens de erro em inglês, apontando o campo e a correção esperada.
- `size=16` é o caminho principal e testado. 32 e 64 são aceitos.

## Critérios de aceite
- [ ] CA1 Os dois exemplos de spec do PLAN §3.4 validam sem erro.
- [ ] CA2 Specs inválidas (sem `reference` em modo referência, nome com espaço, `size=20`, campo extra) geram `ValidationError` com o caminho do campo.
- [ ] CA3 `TextureSpec.json_schema()` é JSON válido, e todo campo tem `description`.
- [ ] CA4 Ida e volta: `TextureSpec.model_validate_json(spec.model_dump_json()) == spec`.
- [ ] CA5 `Color("#3fd4c8").rgba == (63, 212, 200, 255)`, e hex inválido gera erro.
- [ ] CA6 Os modelos são imutáveis (atribuição gera erro).

## Testes
Unit + Hypothesis (gerar `Color` aleatória, ida e volta hex ↔ rgba).
