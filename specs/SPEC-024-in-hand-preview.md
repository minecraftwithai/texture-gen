# SPEC-024 — Prévia do item na mão

- **Status:** Done
- **Fase:** 3
- **Depende de:** SPEC-009, SPEC-020, SPEC-023
- **Pacotes afetados:** `src/texture_gen/domain/spec.py`, `src/texture_gen/core/preview/`, `src/texture_gen/pipeline/stages.py`,
  `src/texture_gen/application/drawing_guide.md`, `src/texture_gen/adapters/mcp/server.py`

## Contexto
O jogo mostra o item na mão com a mesma textura do inventário, com 1 pixel de espessura e na posição definida pelo modelo
(`item/handheld` ou `item/generated`). A prévia só mostrava o item no slot: um cabo curto ou um item pequeno demais só
aparecia dentro do jogo.

## Objetivo
A prévia de um item mostra como ele fica na mão, na visão do próprio jogador e na de quem olha para ele.

## Escopo
- Novo `TextureSpec.in_hand`: `"handheld"` (ferramentas, armas, cajados) ou `"generated"` (os demais itens).
- Pose própria (`HandPose`), com os números do `display` do modelo: tamanho, posição e inclinação.
- Uma linha a mais na prévia: 1ª pessoa, 3ª pessoa de lado e 3ª pessoa de frente, com um boneco neutro.

## Fora de escopo
- Gerar os arquivos de modelo do mod (SPEC-010).
- Mão esquerda, animações, uso do item (arco puxado, escudo erguido) e itens com modelo 3D próprio.
- Skin de jogador: o boneco é da ferramenta, e a prévia funciona sem o Minecraft instalado.

## Interface
```python
class ItemDisplay(DomainModel):
    rotation: tuple[float, float, float]
    translation: tuple[float, float, float]   # -80..80
    scale: float                              # 0..4

class HandPose(DomainModel):
    parent: Literal["handheld", "generated"] = "handheld"
    thirdperson: ItemDisplay | None = None
    firstperson: ItemDisplay | None = None

class TextureSpec(DomainModel):
    in_hand: Literal["handheld", "generated"] | HandPose | None = None
```

## Regras e comportamento
- Cada pixel visível vira uma caixa de 1 pixel de espessura; o item ocupa sempre 16 unidades, seja 16×16 ou 32×32.
- As posições são as de `models/item/handheld.json` e `generated.json` do Minecraft 26.4.1, guardadas como dados.
- 3ª pessoa: braço direito na pose de segurar (18° para a frente), projeção ortográfica, a mesma escala nas duas vistas.
- 1ª pessoa: câmera do jogo parada, campo de visão de 70°, tela 16:9, com céu, chão e mira para dar a referência.
- Luz simplificada: as faces grandes do item ficam com as cores da textura e as bordas, mais escuras.
- Não altera a textura nem as métricas, e vale também depois do `patch_texture`. Em bloco ou entidade: erro.

## Critérios de aceite
- [x] CA1 `in_hand` acrescenta a linha à prévia, sobrevive ao `patch_texture` e não muda os bytes da textura.
- [x] CA2 Em 3ª pessoa, o item encosta na mão direita e a ponta fica para a frente e para cima.
- [x] CA3 Em 1ª pessoa, o item fica na metade direita da tela, com a ponta para cima.
- [x] CA4 A mesma arte em 16×16 e em 32×32 ocupa o mesmo espaço na mão.
- [x] CA5 `handheld` aparece maior que `generated` em 3ª pessoa.
- [x] CA6 Bloco e entidade com `in_hand` dão erro claro.
- [x] CA7 Uma `HandPose` maior mostra o cabo atrás da mão, sem falhas no desenho; o que ela omite vem do `parent`.

## Testes
Unit (posições, tamanho, luz), integração com o serviço e revisão visual com a espada do jogo.

## Notas
- `HandPose` entrou na revisão com o usuário: o cajado na pose de espada ficava curto, sem cabo atrás da mão.
- Decisão: a IA escolhe a pose, porque a textura não diz se o item é uma ferramenta.
- Decisão: boneco neutro em vez da skin do Steve, para o foco ficar no item e nada da Mojang entrar na prévia.
- As posições do modelo vêm dos JSON do jogo; a mão, o ângulo do braço, a câmera e o campo de visão foram conferidos no
  código do Minecraft 26.4.1 (`ItemInHandLayer`, `HumanoidModel`, `FirstPersonHandsAndItemsRenderer`, `Camera`).
- Cabo mais longo sem mudar o resto: o guia ensina uma segunda textura 32×32 só para a mão, com o dobro da escala, como as
  lanças do jogo (`diamond_spear_in_hand`). Não precisou de código novo.
