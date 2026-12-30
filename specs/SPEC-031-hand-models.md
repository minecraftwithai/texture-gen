# SPEC-031 — Itens 3D para a mão

- **Status:** Todo
- **Fase:** 3
- **Depende de:** SPEC-021, SPEC-024, SPEC-030
- **Pacotes afetados:** `src/texture_gen/domain/` (`hand.py`, `spec.py`), `src/texture_gen/core/model/item_json.py`,
  `src/texture_gen/core/preview/held.py`, `src/texture_gen/application/service.py`

## Contexto
No jogo, luneta, tridente e lança têm dois desenhos: um plano, no inventário, e um modelo 3D, na mão. A ferramenta só mostra
o desenho plano na mão. A clava 3D igual à do ogro saiu de um script de fora.

## Objetivo
O Claude faz um item que é 3D na mão e plano no inventário, vê a prévia na mão com o modelo de verdade e recebe os arquivos
do jogo.

## Escopo
- `kind='item'` passa a aceitar `compose.model`: um molde novo ou importado (inclusive uma parte de um mob).
- `in_hand` ganha o formato `HeldModel`: onde se segura, para onde aponta, o ícone do inventário e a pose.
- Prévia: o modelo em 3D e na mão, em primeira e terceira pessoa.
- Saída: textura, `.bbmodel` e `<name>.item.json`, o modelo no formato do jogo.

## Fora de escopo
- Animar o item (puxar, girar): é código do mod.
- Itens que mudam de modelo ao usar (arco, escudo).

## Interface
```python
class HeldModel(DomainModel):
    grip: Vec3 | None = None          # ponto do molde que fica na mão; null: o meio da base
    tip: Literal["up", "down", "north", "south", "east", "west"] = "up"   # para onde a ponta aponta no molde
    icon: str | None = None           # textura plana do inventário, ex.: "ogre_club"
    thirdperson: ItemDisplay | None = None
    firstperson: ItemDisplay | None = None
```
```jsonc
{"name": "ogre_club_in_hand", "kind": "item", "mode": "compose",
 "compose": {"model": "ogre_club_3d", "layers": [{"shape": {"type": "sprite", "name": "ogre_club_3d"}}]},
 "in_hand": {"grip": [14.7, 15.5, -2.5], "tip": "north", "icon": "ogre_club"}}
```

## Regras e comportamento
- O molde é girado em passos de 90° até a ponta apontar para cima e movido até `grip` ficar no centro do item (8, 8, 8). A
  textura não muda: cada face do JSON aponta para o seu pedaço, com a rotação de UV certa.
- Coordenadas do jogo vão de −16 a 32: o modelo passa no máximo 24 pixels de `grip` para cada lado. Passou, erro com a
  medida.
- Parte com rotação vira a `rotation` do elemento: `axis`/`angle` quando é num eixo só, `x`/`y`/`z` quando é em mais de um
  (formato conferido no 26.4.1).
- A mão esquerda é o espelho da direita, como no jogo.
- Sem pose, usa a padrão de um item segurado pelo meio, igual à de uma arma.
- Com `icon`, o jogo mostra o desenho plano no inventário, no chão, na moldura e na prateleira, e o modelo 3D na mão. Sem
  `icon`, o modelo 3D aparece em todo lugar.
- `size` não vale, como em mobs: a textura segue o molde.
- Sem `in_hand`, um item com molde usa o `HeldModel` padrão.

## Critérios de aceite
- [ ] CA1 Para as 6 direções de `tip`, com e sem espelho, cada canto de cada face do JSON recebe o mesmo pixel que no molde.
- [ ] CA2 A clava importada do ogro dá o mesmo resultado do script usado antes: 11 caixas, mesmas medidas e mesma aparência.
- [ ] CA3 A prévia na mão usa o modelo 3D nas três vistas.
- [ ] CA4 O JSON só tem campos que o jogo lê, e as coordenadas ficam entre −16 e 32.
- [ ] CA5 Modelo grande demais dá erro com a medida e o que fazer.
- [ ] CA6 Itens planos com `in_hand` continuam iguais (goldens).

## Testes
Unit e propriedade (mapa de UV em cada orientação), integração (serviço e MCP), golden da prévia.

## Notas
- As regras do JSON foram conferidas no jogo 26.4.1: `spyglass_in_hand`, `iron_spear` e a classe que lê os elementos.
