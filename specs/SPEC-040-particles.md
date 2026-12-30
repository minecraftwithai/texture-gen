# SPEC-040 — Partículas

- **Status:** Review
- **Fase:** 4
- **Depende de:** SPEC-022, SPEC-026, SPEC-029, SPEC-036
- **Pacotes afetados:** `src/texture_gen/domain/` (`types.py`, `particle.py`, `spec.py`), `src/texture_gen/core/particle/`,
  `src/texture_gen/core/preview/`, `src/texture_gen/infra/exporter/kinds.py`, `src/texture_gen/application/drawing_guide.md`

## Contexto
Faísca, fumaça, pó, folha e brilho são o que faz uma magia parecer magia. No jogo, uma partícula são três coisas: imagens
pequenas, um JSON que lista essas imagens e o código que a move. A ferramenta não faz nenhuma, e uma imagem parada não mostra se o
efeito funciona.

## Objetivo
O Claude desenha os quadros, descreve o movimento e **vê o efeito em movimento**. O mod recebe as imagens, o JSON e os números do
movimento.

## Escopo
- `kind='particle'`, com um ou mais quadros.
- `motion`: como nascem, andam, mudam e somem.
- Prévia: os quadros ampliados, uma tira do efeito no tempo e um GIF, em fundo claro e escuro, com um bloco para comparar.
- Export: `textures/particle/`, `particles/<name>.json` e um arquivo com os números do movimento.

## Fora de escopo
- Código Java da partícula e quando ela aparece.
- Efeitos com malha: raio contínuo, anel no chão, rastro de espada.
- Bater em blocos, vento e efeitos prontos ("fogo", "cura"). O Claude descreve o movimento.

## Interface
```python
class Emitter(DomainModel):
    shape: Literal["point", "sphere", "ring", "box", "line"] = "point"
    size: Vec3 = (0, 0, 0)                   # em blocos
    count: int = 8                           # por disparo
    every: int | None = None                 # ticks entre disparos; null: um só

class ParticleMotion(DomainModel):
    emitter: Emitter = Emitter()
    lifetime: tuple[int, int] = (15, 25)     # ticks, sorteado
    direction: Literal["outward", "inward", "up", "given"] = "outward"
    velocity: Vec3 | None = None             # com "given", em blocos por tick
    speed: tuple[float, float] = (0.02, 0.05)
    spread: float = 0.0                      # graus
    gravity: float = 0.0                     # negativo sobe
    drag: float = 0.98                       # quanto da velocidade fica a cada tick
    swirl: float = 0.0                       # graus por tick em volta do centro
    spin: tuple[float, float] = (0, 0)       # a imagem girando, graus por tick
    scale: tuple[tuple[float, float], ...] = ((0, 1), (1, 1))     # (fração da vida, tamanho)
    alpha: tuple[tuple[float, float], ...] = ((0, 1), (1, 0))
    tint: tuple[tuple[float, Color], ...] = ()
    frames: Literal["age", "random", "loop"] = "age"
    frame_ticks: int = 2                     # com "loop": ticks por quadro
    glow: bool = False                       # sempre claro
    blend: Literal["cutout", "translucent", "additive"] = "translucent"

class ParticleSpec(DomainModel):
    frames: tuple[tuple[LayerSpec, ...], ...] = ()     # um desenho por quadro; vazio: compose.layers
    motion: ParticleMotion | None = None
    seed: int = 0
```

## Regras e comportamento
- Tamanho padrão 8×8, o mais comum no jogo. Qualquer tamanho da SPEC-026 vale, igual em todos os quadros. Sem contorno e sem
  `tiling` automáticos.
- Um quadro sai como `<name>.png`. Vários saem como `<name>_0.png`, `<name>_1.png`…, nessa ordem no JSON.
- **O jogo é que decide os quadros:** o JSON é só a lista. `frames='age'` passa por todos ao longo da vida; `random` sorteia um para
  cada partícula; `loop` repete.
- `compose.layers`, se houver, fica embaixo de todos os quadros. Sem `frames`, ele é a imagem única.
- `scale` 1 tem o pixel do tamanho do pixel de um bloco: 8×8 ocupa meio bloco. O `size` do `Emitter` é a medida inteira, não o raio.
- `tint` multiplica a cor da imagem. Com ela, o desenho deve ser em cinza-claro; se não for, aviso.
- A simulação anda em ticks de 1/20 s, na mesma ordem de contas da partícula do jogo: gravidade (0,04 por tick), posição, atrito. O
  giro em volta do centro entra logo depois da posição. A mesma `seed` dá o
  mesmo efeito.
- A prévia dura até a última partícula sumir, com no máximo 5 segundos. A imagem sempre olha para a câmera.
- **Avisos:** partícula que quase não se vê no fundo claro ou no escuro; mais de 100 vivas ao mesmo tempo por emissor, pelo peso
  no jogo; efeito que sai da vista.
- **Números do movimento:** `particle_motion/<name>.json`, dentro de `assets/<modid>/`. O jogo ignora esse arquivo; ele serve para o
  mod, ou uma biblioteca, ler e tocar o efeito igual à prévia. As notas dizem isso. O campo `format` diz a versão do formato (1).
- `motion` ausente: só as imagens e o JSON do jogo, com a prévia dos quadros.
- `particles/<name>.json` existente com outra lista: segue a regra de `overwrite` da SPEC-010.
- O guia ganha uma parte curta: forma simples que se lê a 8 pixels, quadros que perdem massa em vez de só clarear, movimento que
  começa rápido e assenta. Sem receitas de efeitos.

## Critérios de aceite
- [x] CA1 Um e vários quadros geram PNGs e JSON no formato do jogo, na ordem certa.
- [x] CA2 Queda livre, atrito, giro em volta do centro e nascimento em cada forma batem com contas feitas à mão.
- [x] CA3 A mesma spec dá o mesmo GIF, byte a byte.
- [x] CA4 `scale`, `alpha` e `tint` têm o valor certo no começo, no meio e no fim da vida.
- [x] CA5 `frames` nos três modos mostra os quadros esperados.
- [x] CA6 Os avisos de contraste e de quantidade aparecem quando devem e não aparecem na chama do jogo.
- [x] CA7 A geração com 100 partículas e 5 segundos leva menos de 5 s.
- [ ] CA8 (manual) No Chat, "um brilho verde que sobe em espiral e some" sai reconhecível em até três tentativas.
- [ ] CA9 (manual) A partícula aparece no jogo 1.20.1, com uma classe que lê os números do movimento.

## Testes
Unit do movimento, propriedade (determinismo, limites das curvas), golden da tira e integração do export.

## Notas
- Conferido no 1.20.1: `particles/flame.json` tem só `textures`, sem a pasta; `campfire_cosy_smoke` lista 12 quadros. Das 194 imagens de
  `textures/particle/`, 86 são 8×8, 50 são 16×16 e 41 são 32×32.
- A classe que lê `particle_motion/` pode morar numa biblioteca do usuário. O formato fica documentado aqui e não muda sem versão.
