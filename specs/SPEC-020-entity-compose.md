# SPEC-020 — Mobs, fase 2: pintar texturas novas em moldes vanilla

- **Status:** Review
- **Fase:** 3
- **Depende de:** SPEC-017, SPEC-018, SPEC-019
- **Pacotes afetados:** `src/texture_gen/domain/` (novo `model.py`, `compose.py`, `spec.py`, `report.py`),
  novo `src/texture_gen/core/model/`, `src/texture_gen/core/compose/`, `src/texture_gen/core/preview/` (novo
  `model3d.py`), `src/texture_gen/core/validation/`, `src/texture_gen/pipeline/`, `src/texture_gen/application/`,
  `src/texture_gen/adapters/mcp/server.py`

## Contexto
A SPEC-017 só recolore texturas de mob. Para criar um mob a partir de uma imagem, a textura tem que ser **pintada do
zero**, e para isso a ferramenta precisa do **molde**: as caixas do modelo e onde cada face de cada caixa cai no
atlas. Os moldes vanilla não estão no `.jar` (ficam no código Java); a ferramenta passa a trazer alguns, como dados.
Com um molde vanilla, a textura nova funciona hoje num resource pack, substituindo a do mob.

## Objetivo
`mode='compose'` com `kind='entity'`: escolher um molde (`iron_golem`, `zombie`, `creeper`), pintar cada parte e face
com as camadas e materiais da SPEC-018 (e a referência da SPEC-019), e ver o mob em 3D na prévia.

## Escopo
- **Molde** (`domain/model.py`), no sistema de coordenadas do Blockbench (unidade = pixel, y para cima, pés em y = 0,
  frente do mob para −z, +x = lado direito do mob):
  - `ModelSpec {texture_width, texture_height, parts}`;
  - `PartSpec {name, pivot, rotation, cubes, overlay}` (`overlay`: camada externa, como o chapéu, que pode ter
    buracos);
  - `CubeSpec {origin, size, uv, mirror, inflate}` (`origin` = canto mínimo; `size` = largura, altura, profundidade;
    `uv` = canto do layout de caixa do Minecraft).
- **Layout de caixa** (`core/model/uv.py`): para `size (w, h, d)` em `uv (u, v)`: `top (u+d, v, w, d)`,
  `bottom (u+d+w, v, w, d)`, `right (u, v+d, d, h)`, `front (u+d, v+d, w, h)`, `left (u+d+w, v+d, d, h)`,
  `back (u+2d+w, v+d, w, h)`; `sides` = a faixa `(u, v+d, 2d+2w, h)` (direita, frente, esquerda, costas, contínuas).
  `mirror` troca direita e esquerda e espelha cada face.
- **Moldes vanilla** (`core/model/vanilla.py`): `iron_golem` (128×128, `entity/iron_golem/iron_golem`), `zombie`
  (64×64, `entity/zombie/zombie`) e `creeper` (64×32, `entity/creeper/creeper`), conferidos contra o alfa das texturas
  do jogo.
- **Spec**:
  - `kind='entity'` aceita `mode='compose'`; `ComposeSpec.model: str` (nome do molde) é obrigatório com entidade e
    proibido em item/bloco; o atlas tem o tamanho do molde (`size` é ignorado);
  - `LayerSpec.part` (nome da parte), `face` (`front`, `back`, `left`, `right`, `top`, `bottom`, `sides`, `all`;
    padrão `all`) e `cube` (índice; padrão: todos). As coordenadas da forma são **locais à face** (0,0 = canto de cima
    à esquerda da face no atlas). Sem `part`, as coordenadas são do atlas inteiro;
  - `MaterialSpec.emissive: bool`: os pixels desse material também vão para `<nome>_emissive.png` (camada que brilha,
    como os olhos da aranha e o brilho do Warden).
- **Pipeline** `compose`+`entity`: `resolve_palette` → `compose` (pinta face a face) → `post_process` só com clamp →
  `validate` → `render_preview`.
- **Validação**: métrica `uv_coverage` (fração das faces do molde pintada); regras `UNPAINTED_FACE` (aviso: face de
  parte não-overlay com pixel transparente) e `PAINT_OUTSIDE_UV` (info: pixel pintado fora de qualquer face).
- **Prévia**: atlas com grade (SPEC-017) e uma linha `FRONT | RIGHT | BACK | 3/4` com o molde renderizado em 3D
  (projeção ortográfica, z-buffer, luz por face como no jogo: topo 1.0, frente/costas 0.8, lados 0.6, base 0.5).
- **Service e MCP**: `TextureService.models()` e ferramenta `list_models`: para cada molde, textura vanilla, tamanho e,
  por parte, o retângulo de cada face (para o Claude saber os tamanhos locais); `generate_texture` grava a camada
  emissiva quando houver.

## Fora de escopo
- Moldes novos e export `.bbmodel`: SPEC-021.
- Animação, poses e mods.

## Interface
```python
def face_rects(cube: CubeSpec) -> dict[CubeFace, tuple[int, int, int, int]]   # (u, v, w, h)
def uv_mask(model: ModelSpec) -> Mask
def get_model(name: str) -> VanillaModel          # VanillaModel(model: ModelSpec, texture: str)
def list_models() -> list[str]
def render_model(atlas: RGBAImage, model: ModelSpec, yaw: float, pitch: float, scale: int) -> RGBAImage
```

## Regras e comportamento
- Parte, cubo ou molde inexistente → erro que lista os válidos.
- Forma fora da face é recortada na face; uma forma que não cobre nada é `SpecError`.
- O desenho do material (`pattern`) é amostrado em coordenadas do atlas (o tile segue pelo atlas inteiro).
- `bevel`/`dome` são calculados por face.
- A camada emissiva só é escrita quando algum material é `emissive`; `patch_texture` não a altera (nota no retorno).

## Critérios de aceite
- [x] CA1 `face_rects` segue o layout de caixa; `mirror` troca direita/esquerda; `uv_mask` cobre exatamente as faces.
- [x] CA2 Os três moldes vanilla cabem no atlas, sem faces sobrepostas entre partes não-overlay.
- [x] CA3 Spec: `entity` + `compose` exige `model`; parte/face/cubo inválidos dão erros que listam os válidos.
- [x] CA4 Uma camada com `part` + `face` pinta só aquele retângulo do atlas; `sides` pinta a faixa contínua.
- [x] CA5 `fill` em todas as partes dá `uv_coverage = 1` e nenhum `UNPAINTED_FACE`; faltando uma face, o aviso cita a
  parte e a face.
- [x] CA6 Material `emissive` gera `<nome>_emissive.png` só com esses pixels.
- [x] CA7 `render_model`: a frente de um cubo pintado de vermelho na face `front` aparece vermelha na vista `FRONT`; é
  determinístico.
- [x] CA8 `list_models` (service e MCP) devolve os moldes com os retângulos das faces.
- [x] CA9 Golden da prévia de uma entidade composta no molde `creeper`, revisado visualmente.
- [ ] CA10 (manual, dev) A textura num resource pack aparece certa no jogo para golem de ferro, zumbi e creeper.

## Testes
Unit (uv, moldes, render, domínio, compose por face, validação), pipeline, integração e golden.

## Notas
- Geometria vanilla anotada a partir dos modelos do jogo (Java: y para baixo, raiz em y = 24): no molde,
  `x = −x_java`, `y = 24 − y_java`, `z = z_java`.
- 2026-12-20, implementação (Review: falta só o CA10, manual, no jogo):
  - Moldes conferidos contra o alfa das texturas do Minecraft Java 26.4.1: o golem de ferro coincide pixel a pixel; o
    creeper tem 1 pixel opaco fora das faces que já vem no arquivo do jogo (32, 11); no zumbi, só o chapéu
    (overlay) é transparente.
  - Correção do rascunho: o braço e a perna esquerdos do zumbi usam a textura dos direitos espelhada
    (`uv (40, 16)` e `(0, 16)` com `mirror`), como no `HumanoidModel`; a metade de baixo do atlas 64×64 fica vazia.
  - Coordenadas locais da face seguem a orientação do atlas (0,0 = canto de cima à esquerda do retângulo); num cubo
    `mirror` a face aparece espelhada no jogo, como no vanilla.
  - `face_rects` com `mirror` devolve, para `right`, o retângulo que fica do lado direito do mob; o render 3D usa
    o layout sem espelho e reflete x, que é o que o jogo faz.
  - `uv_coverage` conta só as partes que não são overlay (um chapéu pode ter buracos).
  - `post_process` de entidade só faz `clamp`: remover pixels soltos e contorno estragariam faces de 2–4 px.
  - Com referência (SPEC-019), o `RESULT` da linha de comparação é a vista de frente do mob, não o atlas.
  - `patch_texture` não mexe na camada emissiva (ela continua a da geração); a nota fica nas instruções do MCP.
