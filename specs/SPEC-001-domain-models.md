# SPEC-001 — Modelos de domínio

- **Status:** Done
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
- [x] CA1 Os dois exemplos de spec do PLAN §3.4 validam sem erro.
- [x] CA2 Specs inválidas (sem `reference` em modo referência, nome com espaço, `size=20`, campo extra) geram `ValidationError` com o caminho do campo.
- [x] CA3 `TextureSpec.json_schema()` é JSON válido, e todo campo tem `description`.
- [x] CA4 Ida e volta: `TextureSpec.model_validate_json(spec.model_dump_json()) == spec`.
- [x] CA5 `Color("#3fd4c8").rgba == (63, 212, 200, 255)`, e hex inválido gera erro.
- [x] CA6 Os modelos são imutáveis (atribuição gera erro).

## Testes
Unit + Hypothesis (gerar `Color` aleatória, ida e volta hex ↔ rgba).

Implementados em `tests/unit/domain/` (`test_types.py`, `test_color.py`, `test_spec.py`, `test_report.py`; exemplos em
`conftest.py`). Cobertura de `domain/`: 100%.

## Notas
Decisões da implementação (2026-12-06). APIs do Pydantic 2.14.4 conferidas na versão instalada e no Context7
(`/pydantic/pydantic`, docs v2.14.1): `ValidationInfo.data` segue a ordem dos campos, `validate_default=True`,
`RootModel` com raiz posicional e sem `extra`, `frozen` → `frozen_instance`.
- `Color` é um `RootModel[str]` congelado, por isso aceita `Color("#3fd4c8")` posicional e serializa como string no JSON.
  Ele guarda a forma normalizada (minúsculas, sem `ff` de alfa opaco). `RootModel` não aceita `extra="forbid"`, e não
  precisa. `Color.from_rgba(r, g, b, a=255)` foi adicionado para os testes de propriedade e para o `core`.
- Os demais modelos herdam de `domain/base.py::DomainModel` (`frozen=True, extra="forbid"`). Coleções usam `tuple`
  onde a interface não fixou o tipo. `faces` continua `dict` (como na Interface); os valores são imutáveis.
- Regras entre campos são `field_validator` no campo dependente (com `validate_default=True`), não `model_validator`.
  Assim o erro aponta o campo (`loc=('reference',)`, `('faces',)`, `('shape',)`, `('post', 'outline_color')`).
- Regras extras, no espírito de "spec estrita": `reference` só em `mode=reference`; `faces` só em bloco + `describe`;
  `shape` só em item + `describe`; `outline_color` obrigatório com `outline='single'` e proibido nos outros modos.
- `faces` sem `all` precisa de `top` **e** `side`. Fallback documentado no schema: `bottom` → `top`, `front`/`back` → `side`.
- Campos dos sub-modelos (não detalhados nesta SPEC) vieram dos exemplos do PLAN §3.4 e das SPECs 003/004/006/007/008/010.
  Nomes de gerador, downscaler, template e preset são `str` snake_case, e não `Literal`, porque vêm de registries do
  `core` (que o `domain` não pode importar). A existência do nome é verificada no pipeline.
- Vários campos aceitam `"auto"` para defaults que dependem do `kind` (`downscale.method`, `reference.crop`,
  `post.tiling`, `post.outline`); quem resolve é o builder da SPEC-011.
- `ShapeSpec.layers` é `tuple[dict[str, Any], ...]` por enquanto; a SPEC-006 define o modelo `Layer`.
- `Report` ganhou `spec` (resolvida, opcional), a propriedade `passed` (sem issues `error`) e `issues_with(severity)`.
  `TextureResult.texture_paths` é uma tupla de caminhos (um por face).
