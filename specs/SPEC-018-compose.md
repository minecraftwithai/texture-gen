# SPEC-018 — Criação por camadas e materiais vanilla (`mode='compose'`)

- **Status:** Done
- **Fase:** 3
- **Depende de:** SPEC-002, SPEC-007, SPEC-008, SPEC-009, SPEC-011, SPEC-016
- **Absorve:** as camadas livres da SPEC-006 (os templates de item continuam lá)
- **Pacotes afetados:** `src/texture_gen/domain/` (`types.py`, `spec.py`, novo `compose.py`),
  novo `src/texture_gen/core/compose/`, `src/texture_gen/pipeline/` (`builders.py`, `stages.py`, `resolve.py`),
  `src/texture_gen/application/service.py`, `src/texture_gen/adapters/mcp/server.py`

## Contexto
Hoje a ferramenta tem três modos, e nenhum deixa o Claude **criar uma coisa nova com controle**:

| Modo | O que faz | Por que não basta |
|---|---|---|
| `vanilla` | Recolore uma textura do jogo | O desenho é sempre o do jogo |
| `describe` | Ruído procedural (pedra, minério) | O Claude não escolhe formas nem posições; item não existe (SPEC-006 Todo) |
| `reference` | Reduz uma foto | Sai uma foto pixelada, não pixel art |

Nos testes com o usuário (rubi v2 e Golem de Rubi) o Claude teve que desenhar pixel a pixel ou escrever scripts por
fora. O pedido do usuário: "me gera um bloco/item/mob que não existe, baseado nesta imagem, e que funcione", com o
vanilla como base de estilo, não de forma.

## Objetivo
Um modo `compose` em que a textura é descrita como **camadas de formas preenchidas com materiais**. Os materiais
tiram o desenho (rachaduras, veios, grão) de texturas vanilla e a cor de uma rampa no estilo do jogo, e o sombreamento
é automático. O Claude controla o que vai onde; a ferramenta garante a cara de Minecraft.

## Escopo
- `Mode.COMPOSE = "compose"` e `TextureSpec.compose: ComposeSpec | None` (obrigatório com `mode='compose'`, proibido
  nos outros modos). Vale para `kind` `item` e `block` nesta SPEC (entidade: SPEC-020).
- **Materiais** (`ComposeSpec.materials: dict[nome, MaterialSpec]`):
  - `color`: cor base (tom do meio) da rampa;
  - `shades` (2–8, padrão 4), `hue_shift` (padrão 0.08) e `contrast` (padrão 1.0): a rampa (`build_ramp`, SPEC-002);
  - `pattern`: `'flat'` (padrão), `'noise'` (fBm com o seed) ou `'vanilla:<textura>'` (ex.:
    `'vanilla:block/cobblestone'`): a luminosidade da textura do jogo, repetida (tile) pela tela, vira o desenho;
  - `pattern_strength` (0–1, padrão 1): quanto o desenho varia os tons (0 = tom base liso).
- **Formas** (`LayerSpec.shape`, união discriminada por `type`), em pixels da textura, regra do centro do pixel, sem
  antialiasing:
  - `fill` (padrão): a tela toda;
  - `rect` `{x, y, width, height}`;
  - `ellipse` `{cx, cy, rx, ry}`;
  - `polygon` `{points: [[x, y], ...]}` (≥ 3 pontos, par-ímpar);
  - `line` `{points: [[x, y], ...], width}` (polilinha, ≥ 2 pontos, largura padrão 1);
  - `pixels` `{points: [[x, y], ...]}` (escape para ajuste fino).
- **Camadas** (`ComposeSpec.layers`, ≥ 1, pintadas em ordem):
  - `material`: nome de um material (obrigatório, salvo com `erase`);
  - `shading`: `flat` (padrão), `bevel` (borda de cima/esquerda um tom acima, de baixo/direita um abaixo), `dome`
    (gradiente: mais claro em cima à esquerda, mais escuro embaixo à direita, pela distância ao centro da forma);
  - `mirror`: `none` (padrão), `x` ou `y`: repete a forma espelhada na tela (itens simétricos);
  - `erase: true`: apaga (deixa transparente) em vez de pintar.
- **Pintura**: um mapa de índices (material, tom). Tom = desenho do material quantizado em `shades` níveis + desvio
  do sombreamento, limitado à rampa. A cor final é sempre uma cor da rampa: a paleta resolvida são as rampas dos
  materiais.
- **Pipeline** `compose` (item/bloco): `resolve_palette` (rampas dos materiais) → `compose` → `post_process`
  (órfãos, contorno de item, *sem* luz extra, seamless de bloco, clamp) → `validate` → `render_preview`.
  A etapa carrega as texturas vanilla dos materiais pelo `VanillaLoader` (o core continua puro).
- **Service e MCP**: `generate_texture` aceita a spec nova; as instruções do servidor passam a recomendar `compose`
  para coisas novas, com exemplos de bloco e item.

## Fora de escopo
- Referência como guia (`ref:N`, forma `region`, comparação): SPEC-019.
- Entidades, moldes e camada que brilha: SPEC-020 e SPEC-021.
- Templates prontos de item (`sword`, `ingot`...): continuam na SPEC-006.

## Interface
```python
# domain/compose.py
class MaterialSpec(DomainModel):
    color: Color
    shades: int = 4            # 2..8
    hue_shift: float = 0.08    # 0..0.5
    contrast: float = 1.0      # (0, 3]
    pattern: str = "flat"      # 'flat' | 'noise' | 'vanilla:<block/...|item/...>'
    pattern_strength: float = 1.0

type Shape = Fill | Rect | Ellipse | Polygon | Line | Pixels   # discriminada por "type"

class LayerSpec(DomainModel):
    shape: Shape = Fill()
    material: str | None = None
    shading: Literal["flat", "bevel", "dome"] = "flat"
    mirror: Literal["none", "x", "y"] = "none"
    erase: bool = False

class ComposeSpec(DomainModel):
    materials: dict[str, MaterialSpec]   # >= 1, nomes snake_case
    layers: tuple[LayerSpec, ...]        # >= 1

# core/compose/
def rasterize(shape: Shape, height: int, width: int) -> Mask
def material_ramp(material: MaterialSpec) -> Ramp
def pattern_field(material: MaterialSpec, height: int, width: int,
                  rng: np.random.Generator, vanilla: RGBAImage | None) -> Floats   # 0..1
def compose(spec: ComposeSpec, height: int, width: int, *, seed: int,
            vanilla: Mapping[str, RGBAImage]) -> RGBAImage
```

## Regras e comportamento
- Validação da spec: material de camada que não existe → erro que lista os materiais; camada sem `material` e sem
  `erase` → erro; `pattern` fora do formato → erro com exemplo; nome de textura do padrão segue o `TEXTURE_PATTERN`
  da SPEC-016 e só aceita `block/` e `item/`.
- Desenho do material: `flat` = 0.5; `noise` = fBm normalizado (rng derivado de `(seed, índice do material)`);
  `vanilla:` = luminosidade OKLab dos pixels visíveis, normalizada pelos percentis 2–98, repetida em tile (pixels
  transparentes da textura viram 0.5). Nível = `round(0.5·(shades−1) + (campo−0.5)·strength·(shades−1))`.
- Sombreamento: `bevel` e `dome` somam −1, 0 ou +1 ao nível (a luz vem de cima à esquerda), sempre limitado à rampa.
- Formas fora da tela são recortadas; uma forma que não cobre nenhum pixel é erro (`SpecError` com a camada).
- Determinismo: mesma spec e seed = mesmos bytes.
- Tamanho: `size` (16/32/64) define a tela de item e bloco; coordenadas fora de `[0, size]` são recortadas.

## Critérios de aceite
- [x] CA1 Spec `compose` válida para item e bloco; erros de validação acionáveis (material inexistente, camada sem
  material, `pattern` inválido, `compose` sem `mode='compose'`).
- [x] CA2 Rasterização: `rect` cobre exatamente `w×h`; `ellipse`, `polygon` e `line` são determinísticas, recortam
  na borda e a área do polígono fica a ±1 px da analítica; `pixels` pinta só os pontos.
- [x] CA3 Toda cor da textura pertence à rampa de algum material (paleta 100%).
- [x] CA4 `pattern='vanilla:block/cobblestone'` reproduz o desenho: a ordem de luminosidade dos pixels segue a da
  textura vanilla (correlação de postos > 0.8 com `pattern_strength=1`).
- [x] CA5 `mirror='x'` gera silhueta simétrica; `erase` deixa transparente; camadas posteriores cobrem as anteriores.
- [x] CA6 `bevel`/`dome`: o canto de cima à esquerda da forma é mais claro que o de baixo à direita.
- [x] CA7 Pipeline item: contorno e órfãos do pós-processamento; bloco: seamless. Report sem erros nos exemplos.
- [x] CA8 Determinismo: a mesma spec gera os mesmos bytes; `.spec.json` reproduz a textura.
- [x] CA9 MCP: `generate_texture` aceita `compose`; as instruções explicam o modo com um exemplo de bloco e de item.
- [x] CA10 Golden de um bloco e de um item compostos, revisados visualmente.

## Testes
Unit (domínio, rasterização, materiais, compose), propriedade (Hypothesis: paleta, tamanho, determinismo), pipeline,
integração (service e MCP) e golden.

## Notas
- Decisão: coordenadas em **pixels da textura**, não 0–1 como a SPEC-006 previa: o Claude pensa em pixels quando lê a
  grade da prévia, e a SPEC-020 reaproveita as mesmas formas dentro das faces de um molde.
- Decisão: o sombreamento é por nível da rampa (não por luz pós-pintura), para nunca sair da paleta e para o desenho do
  material e a luz não brigarem.
- 2026-12-20, implementação:
  - `core/compose/` (`rasterize.py`, `materials.py`, `paint.py`); etapa `Compose` e pipeline `compose`; a paleta
    resolvida são as rampas dos materiais. `ComposeSpec.version` fixa a versão dos padrões `vanilla:` (o service a
    preenche, como no modo vanilla).
  - O rng de cada material vem de `(seed, crc32(nome))`, não da posição: na época o `.spec.json` ordenava as chaves
    e a ordem dos materiais mudava ao recarregar. Desde a SPEC-022 ele preserva a ordem escrita.
  - O ruído (`noise`) também é normalizado pelos percentis 2–98; sem isso o fBm fica perto de 0.5 e o material sai
    quase liso.
  - Visto na revisão dos goldens: com `hue_shift` 0.08 o tom claro de vermelhos puxa para laranja. O padrão continua
    o da SPEC-002; os exemplos de rubi usam 0.03.
