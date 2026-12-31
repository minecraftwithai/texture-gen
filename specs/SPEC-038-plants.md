# SPEC-038 — Plantas

- **Status:** Review
- **Fase:** 4
- **Depende de:** SPEC-022, SPEC-036, SPEC-037
- **Pacotes afetados:** `src/texture_gen/domain/block.py`, `src/texture_gen/core/model/plant.py`,
  `src/texture_gen/pipeline/block_view.py`, `src/texture_gen/infra/exporter/blocks.py`, `src/texture_gen/application/drawing_guide.md`

## Contexto
Flor, broto, cogumelo e plantação são blocos de lâminas cruzadas, com fundo vazio. A ferramenta trata todo bloco como parede:
repete a textura sem emenda e desenha um cubo. A planta sai errada na prévia e no jogo.

## Objetivo
O Claude desenha uma planta como desenha um item, vê a planta no chão e recebe os arquivos, com as fases de crescimento.

## Escopo
- `block.shape`: `cross` (flor), `crop` (plantação), `flat` (deitada, como vitória-régia) e `wall` (colada na parede).
- Planta de dois blocos, com as metades de baixo e de cima.
- Fases de crescimento, uma textura por fase.
- Versão no vaso.
- Ícone do item: a própria planta ou outra textura (semente, fruto).

## Fora de escopo
- Onde nasce, quando cresce e o que solta: código e dados do mod.
- Planta com volume, como um cacto ou uma fruta grande: molde da SPEC-037.
- Árvores: são estruturas.

## Interface
```python
class Stage(DomainModel):
    layers: tuple[LayerSpec, ...]
    upper: tuple[LayerSpec, ...] = ()        # metade de cima, em planta de dois blocos

class BlockSpec(DomainModel):                # soma à SPEC-037
    shape: Literal["cross", "crop", "flat", "wall"] | None = None
    upper: tuple[LayerSpec, ...] = ()
    stages: tuple[Stage, ...] = ()
    ages: tuple[int, ...] | None = None      # idade em que cada fase começa; null: uma por idade
    potted: bool = False
    icon: str | None = None                  # textura do item; null: a planta
```

## Regras e comportamento
- Com `shape`, `tiling` automático fica desligado e o contorno segue as regras de item. O `render` automático é `cutout`.
- As lâminas usam os moldes do jogo (`block/cross`, `block/crop`), que já têm os ângulos certos em cada versão. `flat` e `wall`
  são moldes simples, de uma lâmina visível dos dois lados.
- **Pé no chão:** se a linha de baixo da textura está vazia em `cross`, aviso com a distância até o chão. Em `crop`, o jogo desce o
  desenho 1 pixel, e a prévia mostra isso.
- **Duas metades:** a prévia junta as duas. Se o caule não continua de uma para a outra, aviso com as colunas que não encontram par.
- **Fases:** propriedade `age`, de 0 em diante. `ages` permite menos desenhos que idades, como a batata, que tem 4 para 8.
- Com `stages`, `compose` só precisa da legenda e dos materiais. Fase sem `upper`, em planta de dois blocos, deixa o de cima vazio.
- `potted` escreve `potted_<name>` com o molde do vaso do jogo. Só para `cross`.
- A prévia mostra a planta sobre um bloco de terra, em 3D, com um bloco de 16 ao lado, e todas as fases em fila.
- `shape` e `model` juntos: erro.
- O guia de desenho ganha uma parte sobre plantas: silhueta que se lê de lado, base estreita, poucos tons e buracos entre as
  folhas. Sem plantas prontas.

## Critérios de aceite
- [x] CA1 Uma flor gera os mesmos arquivos, em formato, que a papoula do 1.20.1: blockstate, modelo do bloco e do item.
- [x] CA2 Plantação com 8 fases e com 4 desenhos para 8 idades geram o blockstate certo.
- [x] CA3 Planta de dois blocos usa `half=lower` e `half=upper`, e a emenda ruim é avisada.
- [x] CA4 A textura não é alterada por `tiling`, e a parte vazia continua vazia.
- [x] CA5 Vaso, ícone próprio, planta deitada e de parede geram arquivos válidos.
- [ ] CA6 (manual) Flor, plantação e planta alta aparecem no jogo sem fundo preto e com o pé no chão.

## Testes
Unit, integração do export e golden da prévia (flor, plantação, planta alta).

## Notas
- Conferido no 1.20.1: `poppy` herda de `block/cross`; `wheat` tem `age=0` a `age=7`; `sunflower` usa `half`. O item da papoula
  usa a textura do bloco, com `item/generated`.
