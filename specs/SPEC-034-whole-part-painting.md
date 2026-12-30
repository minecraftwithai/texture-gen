# SPEC-034 — Pintura da peça inteira

- **Status:** Review
- **Fase:** 3
- **Depende de:** SPEC-022, SPEC-033
- **Pacotes afetados:** `src/texture_gen/domain/compose.py`, `src/texture_gen/core/compose/coat.py`,
  `src/texture_gen/core/model/surface.py`, `src/texture_gen/application/drawing_guide.md`

## Contexto
Hoje cada face é pintada por separado, em coordenadas dela. Um degradê das costas até a barriga pede contas diferentes nas
seis faces, e as escamas não se encontram nas quinas. O `trench_leviathan` precisou de 1.092 camadas para isso.

## Objetivo
Uma camada cobre todas as faces de uma peça (ou de uma corrente de peças) com um desenho que continua de uma face para a outra.

## Escopo
- Nova forma `coat`, só com `part`, com os tons em caracteres de `legend`.
- Quatro desenhos: `gradient` (também barriga clara), `scales`, `plates`, `spots`.
- Serve para pele, pelo, armadura, casca de árvore, pedra e gelo.

## Fora de escopo
- Escolher cores ou desenhar olhos, bocas e detalhes: isso é do Claude, com `grid` por cima.
- Texturas sem modelo.

## Interface
```python
class Coat(DomainModel):              # LayerSpec.shape
    type: Literal["coat"]
    pattern: Literal["gradient", "scales", "plates", "spots"]
    tones: str                        # gradient: do começo ao fim; os outros: da borda ao centro
    toward: Literal["down", "up", "front", "back", "left", "right"] = "down"
    size: float = 4                   # escama, placa ou mancha; no degradê, altura dos dentes
    spacing: float | None = None      # spots: distância entre as manchas (padrão: 3 × size)
    edge: Literal["jagged", "straight", "dither"] = "jagged"    # gradient: como um tom vira outro
    area: Area = Area()               # x, y, z: [de, até], de 0 a 1 da peça
    span: Literal["part", "group"] = "part"   # medir cada peça, ou a corrente inteira
```
```jsonc
{"part": "tail", "shape": {"type": "coat", "pattern": "gradient", "tones": "kdml"}},
{"part": "tail", "shape": {"type": "coat", "pattern": "scales", "tones": "k..l", "toward": "back"}},
{"part": "tail", "shape": {"type": "coat", "pattern": "gradient", "tones": "wv", "area": {"y": [0, 0.3]}}}
```

## Regras e comportamento
- Cada pixel é pintado pela posição dele no espaço, com o modelo reto. Por isso o desenho passa pelas quinas e de um gomo
  ao outro.
- `.` em `tones` não pinta: escamas só com a borda deixam o degradê de baixo aparecer.
- `area`: x 0 é a esquerda do mob, y 0 é embaixo, z 0 é a frente. No degradê, os tons se dividem dentro dela, e a borda dela também
  segue `edge`.
- `scales`: fileiras alternadas, com a ponta para `toward`. `plates`: pedaços irregulares com emenda. `spots`: manchas com
  distância mínima entre elas.
- `mirror: "x"` faz os lados direito e esquerdo iguais. `"y"` não vale.
- `face` e `cube` limitam o que é pintado. `erase` vale. `material` e `shading` não, como em `grid`.
- O acaso vem de `spec.seed`, da peça e do desenho, não da ordem das camadas: acrescentar uma camada não muda as outras.
- Peças com a textura de outra não são pintadas duas vezes.

## Critérios de aceite
- [x] CA1 Num degradê reto, pixels à mesma altura têm o mesmo tom em todas as faces.
- [x] CA2 Pixels vizinhos de faces diferentes, na quina, caem na mesma placa ou mancha.
- [x] CA3 `span: "group"` numa corrente vai do primeiro ao último tom sem voltar atrás.
- [x] CA4 `area` pinta só dentro dela; a borda `jagged` não passa de `size` pixels.
- [x] CA5 `mirror: "x"` dá lados iguais nos quatro desenhos.
- [x] CA6 Mesma seed, mesmos bytes; outra camada antes não muda o desenho; outra seed muda.
- [x] CA7 Usar `coat` sem `part`, com `material` ou com `mirror: "y"` dá erro que diz o que mudar.
- [x] CA8 Uma peça importada, com `faces`, também é pintada pela posição.
- [x] CA9 Um modelo de 200 caixas com 4 `coat` pinta em menos de 2 s.

## Testes
Unit em `core/compose/coat.py` e `core/model/surface.py`; golden dos quatro desenhos.

## Notas
- As manchas de uma corrente são sorteadas juntas: a distância entre elas vale de um gomo ao outro.
- Não é gerador de textura (SPEC-022): o Claude escolhe desenho, tons, tamanho e lugar, e pinta por cima.
