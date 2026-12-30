# SPEC-029 — Texturas animadas

- **Status:** Review
- **Fase:** 3
- **Depende de:** SPEC-016, SPEC-022, SPEC-026
- **Pacotes afetados:** `src/texture_gen/domain/animation.py`, `src/texture_gen/core/animation/`,
  `src/texture_gen/application/` (`service.py`, `layout.py`), `src/texture_gen/infra/` (`vanilla.py`, `image_io.py`)

## Contexto
Lava, fogo, magma, lanterna do mar e itens que brilham são texturas animadas: um PNG com os quadros empilhados e um arquivo
`.png.mcmeta` com o tempo de cada um. O jogo tem 63 arquivos assim. A ferramenta só faz imagens paradas e, ao recolorir a lava, fica
só com o primeiro quadro.

## Objetivo
O Claude cria uma textura animada desenhando os quadros, pedindo um movimento calculado ou recolorindo uma animação do jogo.

## Escopo
- Campo `animation` em `TextureSpec`, para itens e blocos.
- Quadros desenhados: camadas por cima do desenho base.
- Movimentos calculados: `scroll` (lava, água), `pulse` (brilho que vai e volta), `shine` (reflexo que passa), `flicker`
  (chama).
- `mode='vanilla'` com `animation: "vanilla"`: mantém todos os quadros e o tempo do jogo.
- Saída: PNG empilhado, `.png.mcmeta`, GIF para o usuário ver e uma fileira com os quadros na prévia.

## Fora de escopo
- Mobs: a textura deles não usa `.mcmeta`; o movimento é do modelo (ferramenta `anima3d`).
- Quadros de tamanhos diferentes.

## Interface
```python
class Frame(DomainModel):
    layers: tuple[LayerSpec, ...] = ()                 # por cima de compose.layers
    faces: dict[Face, tuple[LayerSpec, ...]] = {}      # com compose.faces
    replace: bool = False                              # sem o desenho base por baixo
    time: int | None = None                            # em ticks (20 por segundo)

class Animation(DomainModel):
    frames: tuple[Frame, ...] = ()     # quadros desenhados (2+), ou
    effects: tuple[Scroll | Pulse | Shine | Flicker, ...] = ()   # movimento calculado
    count: int = 8                     # quadros dos efeitos
    frametime: int = 2                 # ticks por quadro
    rest: int = 0                      # ticks a mais no primeiro quadro (pausa)
    interpolate: bool = False          # o jogo mistura um quadro com o seguinte
    pingpong: bool = False             # vai e volta: 0 1 2 1

class TextureSpec:
    animation: Animation | Literal["vanilla"] | None = None
```
```jsonc
{"animation": {"effects": [{"type": "pulse", "colors": ["g", "h"], "amount": 0.25}], "count": 8, "frametime": 3}}
```

## Regras e comportamento
- Todo movimento calculado fecha o ciclo: depois do último quadro vem o primeiro, sem salto.
- `scroll` anda um número inteiro de voltas (`x`, `y`) e dá a volta pela borda. Exige `count` que divida o tamanho.
- `pulse` clareia as cores citadas (caracteres da legenda, materiais ou `#RRGGBB`) e volta; sem `colors`, a textura toda.
  `amount` negativo escurece. As cores são as do desenho, mesmo depois de outro efeito.
- `shine` passa uma faixa clara na diagonal, do alto à esquerda para baixo à direita, só sobre pixels já pintados.
- Todo efeito aceita `area` (só um retângulo, como a boca da fornalha) e `faces` (só algumas faces).
- `flicker` ondula as linhas para os lados, mais no alto e nada na base, com a `seed`.
- `frames` e `effects` juntos: os efeitos valem sobre os quadros desenhados, e `count` é o número de quadros.
- Uma face de bloco que não muda em nenhum quadro sai parada, sem `.mcmeta`.
- `edits` valem em todos os quadros. `patch_texture` numa textura animada gera tudo de novo com os novos `edits`.
- A validação olha cada quadro; o relatório junta os avisos iguais e diz em qual quadro o problema aparece.
- Um efeito que não mudaria nada (face ou cor que não existe) dá erro.
- Avisos: `SAME_FRAMES` quando todos os quadros são iguais; `LONG_ANIMATION` acima de 64 quadros.
- `mode='vanilla'` de uma textura animada, sem `animation`, avisa com `STILL_FRAME` que só o primeiro quadro foi usado.
- O jogo lê `.mcmeta` ao lado do PNG: `{"animation": {"frametime": 2, "interpolate": true, "frames": [...]}}`.

## Critérios de aceite
- [x] CA1 Quadros desenhados saem empilhados na ordem, com o `.mcmeta` no formato do jogo.
- [x] CA2 Cada efeito fecha o ciclo: a mudança do último para o primeiro quadro não é maior que entre os outros.
- [x] CA3 Recolorir `block/lava_still` com `animation: "vanilla"` mantém os 20 quadros e o tempo do jogo.
- [x] CA4 Bloco com `faces`: só as faces que mudam são animadas.
- [x] CA5 A prévia traz a fileira de quadros e o GIF abre com a duração certa.
- [x] CA6 `patch_texture` funciona numa textura animada e a spec salva reproduz os mesmos bytes.
- [x] CA7 Sem `animation`, nada muda nos arquivos gerados.

## Testes
Unit (efeitos, `.mcmeta`), propriedade (ciclo), integração (serviço e MCP, com um Minecraft de teste).

## Notas
- Decisão: rodar as etapas de desenho uma vez por quadro (etapa `animate`). O desenho, o pós-processamento e a validação não precisam saber de animação.
- 2026-12-30: a leitura do jogo passou a usar o `.mcmeta` para separar quadros. Antes cortava pela metade texturas altas que não
  são animadas (`entity/witch/witch`, `entity/strider/strider`).
- 2026-12-30: o limite da prévia subiu de 1024 para 1568 pixels: um bloco com cinco faces e `compare_with` não cabia.
- `mode='vanilla'` recolore todos os quadros como um grupo só: a mesma cor do jogo vira a mesma cor em todos.
