# SPEC-037 — Blocos com modelo

- **Status:** Review
- **Fase:** 4
- **Depende de:** SPEC-021, SPEC-031, SPEC-033, SPEC-036
- **Pacotes afetados:** `src/texture_gen/domain/` (`spec.py`, `block.py`, `sketch.py`), `src/texture_gen/core/model/block_json.py`,
  `src/texture_gen/core/preview/ground.py`, `src/texture_gen/pipeline/` (`stages.py`, `block_view.py`),
  `src/texture_gen/application/block_files.py`, `src/texture_gen/infra/exporter/` (`blocks.py`, `registry.py`)

## Contexto
`kind='block'` só faz cubos inteiros. Altar, mesa, lanterna, livro aberto, ninho, sino e caldeirão têm forma própria. A ferramenta já
desenha em moldes de caixas, para mobs e itens 3D, mas recusa isso em blocos.

## Objetivo
O Claude monta um bloco com as peças que quiser, pinta, vê no chão ao lado de um bloco do jogo e recebe os arquivos do mod.

## Escopo
- `kind='block'` aceita `compose.model`: molde novo ou importado, com `parent`, `at`, `repeat` e `mirror_as`.
- `block` na spec: estados, colocação e transparência.
- Estados: cada valor de uma propriedade pode ter outro desenho, outro molde ou os dois (aceso e apagado, inteiro e quebrado).
- Modelo do item do bloco, com pose para o inventário e para a mão.
- Prévia no chão, com um cubo de 16 para comparar, e uma vista por estado.

## Fora de escopo
- Forma de colisão, luz e comportamento: código do mod. Uma nota sugere a caixa de colisão medida no molde.
- Bloco com partes que se movem: GeckoLib (anima3d, SPEC-009).
- Escadas, lajes, cercas e muros: os moldes do jogo já servem. Podem ganhar SPEC própria.
- Bloco que ocupa mais de um espaço, fora o par de baixo e de cima da SPEC-038.

## Interface
```python
class BlockLook(DomainModel):
    model: str | ModelSpec | None = None      # null: o molde de compose
    layers: tuple[LayerSpec, ...] = ()        # por cima do desenho principal; com molde próprio, o desenho todo
    faces: dict[Face, tuple[LayerSpec, ...]] = {}  # o mesmo, em cubo com faces

class BlockSpec(DomainModel):
    placement: Literal["auto", "simple", "facing", "axis"] = "auto"
    states: dict[str, BlockLook] = {}         # "lit=true", "stage=2"
    render: Literal["auto", "solid", "cutout", "translucent"] = "auto"
```
```jsonc
{"name": "altar", "kind": "block", "mode": "compose",
 "compose": {"model": {"parts": [{"name": "base", "cubes": [...]}, {"name": "top", "cubes": [...]}]}, "layers": [...]},
 "block": {"placement": "facing", "states": {"broken=true": {"layers": [...]}}}}
```

## Regras e comportamento
- O bloco ocupa de 0 a 16 em cada eixo; o molde pode passar, no limite do jogo: de −16 a 32. Passar para os lados ou para baixo
  dá aviso, porque aquela parte some quando o bloco sai da tela. Passar só para cima é informação.
- O chão é y = 0. A frente aponta para o norte, e `facing` gira o bloco para o jogador.
- Face encostada na borda do bloco recebe `cullface`. As outras nunca recebem, para não abrir buracos.
- As rotações seguem a SPEC-036, inclusive o ajuste e o aviso.
- `states` só cita combinações diferentes do padrão. O blockstate escrito cobre todas, incluindo as de `placement`. O valor padrão
  que ninguém escreveu é deduzido: `lit=true` traz `lit=false`, e `level=2` traz 0 e 1. Com palavras, cite todas (`{}` é o
  desenho principal). Quando dois estados servem, vale o que cita mais propriedades.
- Propriedade de estado com nome ou valor inválido (fora de `[a-z0-9_]+`): erro.
- Todos os estados com o mesmo molde usam o mesmo atlas, com uma textura por desenho.
- `render='auto'`: `solid` sem transparência, `cutout` com pixels vazios, `translucent` com alfa parcial. No Forge vai em
  `render_type`, dentro do modelo. No Fabric, uma nota diz o que registrar.
- `particle` do modelo é a textura da maior face.
- Cubos por `faces` continuam como estão. `faces` e `model` juntos: erro.
- `ExportSpec.block_state` continua valendo quando `block` não é usado.

## Critérios de aceite
- [x] CA1 Cada canto de cada face do JSON recebe o mesmo pixel que na prévia, inclusive com `mirror_as` e `repeat`.
- [x] CA2 `cullface` aparece em toda face na borda do bloco e em nenhuma outra.
- [x] CA3 O blockstate cobre todas as combinações dos estados com a colocação, sem repetição.
- [x] CA4 Dois estados que só mudam o desenho usam o mesmo modelo-pai e texturas diferentes.
- [x] CA5 `render='auto'` escolhe certo nos três casos, e o arquivo segue o carregador de mods.
- [x] CA6 Molde fora do limite do jogo e estado inválido dão erro que diz o que mudar.
- [x] CA7 Blocos de cubo já existentes dão os mesmos bytes (goldens).
- [ ] CA8 (manual) Um altar com dois estados e uma lanterna aparecem certos no jogo, no chão, na mão e no inventário.

## Testes
Unit e propriedade (UV e `cullface`), integração do export, golden da prévia.

## Notas
- `lantern` e `template_lantern` do 1.20.1 mostram o formato: caixas com `cullface` só na borda e textura por variável.
