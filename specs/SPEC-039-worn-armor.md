# SPEC-039 — Armadura vestida

- **Status:** Review
- **Fase:** 4
- **Depende de:** SPEC-020, SPEC-021, SPEC-024, SPEC-034, SPEC-036
- **Pacotes afetados:** `src/texture_gen/core/model/` (`vanilla.py`, `armor.py`),
  `src/texture_gen/core/preview/` (`worn.py`, `figure.py`), `src/texture_gen/pipeline/armor_view.py`,
  `src/texture_gen/domain/` (`spec.py`, `armor.py`), `src/texture_gen/infra/exporter/armor.py`

## Contexto
Uma armadura tem duas artes: os quatro ícones do inventário, que a ferramenta já faz, e a textura que envolve o corpo, que ela não
faz. No jogo, essa textura são dois desenhos de 64×32: um para capacete, peitoral e botas, e outro para as calças.

## Objetivo
O Claude pinta a armadura no corpo, vê vestida e recebe as texturas com o nome que o jogo procura.

## Escopo
- Moldes `armor_outer` (capacete, peitoral, braços e botas) e `armor_leggings` (calças e cintura), pintados por parte e face.
- Prévia vestida num corpo neutro: frente, costas, lado e cada peça sozinha.
- Peças 3D: um molde novo ligado ao corpo (chifres, ombreiras, capa curta), com `parent` igual a uma parte do corpo.
- Export das duas camadas com o nome do material.

## Fora de escopo
- Proteção, durabilidade e efeitos: código do mod.
- Os quatro ícones: continuam como `kind='item'`, um por peça.
- Enfeites (*trims*), armadura de cavalo e élitros.
- Animar a armadura: anima3d, SPEC-009.

## Interface
```python
class ArmorSpec(DomainModel):
    material: str                                   # "salamander" → salamander_layer_1.png
    layer: Literal["outer", "leggings", "full"]     # full: tudo numa textura, com peças 3D
    body: Literal["wide", "slim"] = "wide"          # corpo da prévia
    show: tuple[Literal["helmet", "chestplate", "leggings", "boots"], ...] = ()   # vazio: a camada toda
```
```jsonc
{"name": "salamander_outer", "kind": "entity", "mode": "compose",
 "compose": {"model": "armor_outer", "layers": [{"part": "chestplate", "shape": {"type": "coat", ...}}]},
 "armor": {"material": "salamander", "layer": "outer"}}
```

## Regras e comportamento
- As partes têm nome de peça: `helmet`, `chestplate`, `right_sleeve`, `left_sleeve`, `right_boot`, `left_boot`, `belt`, `right_legging`
  e `left_legging`. `helmet_outer` é a segunda casca do capacete, meio pixel para fora, que o jogo também desenha.
- Bota e perna ocupam a mesma área do molde do jogo, cada uma na sua camada. As armaduras do jogo pintam só as 6 linhas de baixo da
  bota e as 5 de baixo do cinto. Passar mais de 2 linhas disso dá aviso, porque cobre a outra peça; bota de cano alto é permitida.
- No molde do jogo, o lado esquerdo é o espelho do direito. Um desenho diferente em cada lado pede peça 3D.
- A folga é a do jogo: 1 pixel na camada de fora e 0,5 nas calças, com 0,1 a menos nas pernas e botas. A prévia mostra as duas juntas quando a outra camada já existe.
- Pixel vazio mostra o corpo. Não é erro: capacete aberto e saia rasgada são assim.
- `mode='vanilla'` aceita `models/armor/<material>_layer_1` e `_2`, para recolorir uma armadura do jogo.
- **Export:**
  - 1.20.1: `textures/models/armor/<material>_layer_1.png` e `_layer_2.png`. O Forge procura no `modid` do material, e uma nota
    diz o nome a registrar.
  - Versões com armadura por arquivo (SPEC-036): as pastas e o JSON daquela versão, conferidos na implementação.
- Peças 3D pedem `layer='full'`: o Claude escreve só as peças novas, com `parent` igual a uma parte do corpo, e a ferramenta junta as
  oito partes da armadura, todas numa textura só. Peça nova com o nome de uma parte toma o lugar dela.
- Com peças 3D, a textura plana não basta: o resultado é um `.bbmodel`, com os ossos `armorHead`, `armorBody`, `armorRightArm`,
  `armorLeftArm`, `armorRightLeg`, `armorLeftLeg`, `armorRightBoot` e `armorLeftBoot`, que a SPEC-009 do anima3d exporta. O export
  daqui avisa isso.

## Critérios de aceite
- [x] CA1 Cada pixel das texturas de ferro e diamante do 1.20.1 cai na mesma parte e face que no jogo.
- [x] CA2 Pintar só `chestplate` não muda pixels das outras peças.
- [x] CA3 A prévia vestida tem a folga certa, com corpo largo e fino.
- [x] CA4 As duas camadas saem com nome e pasta do 1.20.1.
- [x] CA5 Recolorir uma armadura do jogo mantém o desenho.
- [x] CA6 Armadura com peças 3D gera um `.bbmodel` com os oito ossos citados, e o anima3d consegue ler.
- [ ] CA7 (manual) O conjunto aparece no jogador, andando e agachado.

## Testes
Unit (mapa das peças), golden da prévia vestida, integração do export.

## Notas
- Conferido no 1.20.1: todas as texturas de `models/armor/` são 64×32. O couro tem uma camada extra, `_overlay`, sem tinta.
- Os nomes dos ossos são os da armadura de exemplo do GeckoLib 4.8.6 (`wolf_armor.geo.json`).
- O corpo da prévia é liso, sem rosto e sem textura da Mojang.
