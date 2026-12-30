# SPEC-028 — Formas que engrossam e afinam

- **Status:** Review
- **Fase:** 3
- **Depende de:** SPEC-022, SPEC-023, SPEC-027
- **Pacotes afetados:** `src/texture_gen/domain/compose.py`, `src/texture_gen/core/compose/taper.py`,
  `src/texture_gen/application/drawing_guide.md`

## Contexto
`band` leva uma seção de largura fixa por um eixo: serve para lâminas e cabos. Clava, chifre, garrafa, dente e chama mudam
de largura, e o Claude os desenhava à mão, linha por linha. Foi assim que a clava saiu torta. A versão boa em 16×16 veio
de um contorno calculado fora da ferramenta.

## Objetivo
Uma forma que muda de largura ao longo de um eixo reto ou curvo, calculada, simétrica e com luz e contorno.

## Escopo
- Nova forma `taper` em `LayerSpec.shape`.
- Eixo com 2 ou mais pontos, reto ou curvo.
- Largura em qualquer ponto do eixo, com transição suave ou reta entre elas.
- Tons do lado da luz para o da sombra, e contorno de 1 pixel.

## Fora de escopo
- Formas que não têm eixo (use `grid`, `polygon` ou `ellipse`).
- Seções assimétricas.

## Interface
```python
class Taper(DomainModel):             # LayerSpec.shape
    type: Literal["taper"]
    points: tuple[Point, ...]         # 2+ pontos do eixo, em pixels; [7.5, 0] fica entre as colunas 7 e 8
    widths: tuple[tuple[float, float], ...]   # [[posição 0..1, largura em pixels], ...]
    section: str                      # tons, do lado da luz para o da sombra; esticados até a largura
    outline: str | None = None        # 1 caractere, ou 2: lado da luz e lado da sombra
    smooth: bool = True               # curva entre os pontos e entre as larguras; False: retas
    cap: Literal["flat", "round"] = "flat"
```
```jsonc
// uma clava de 16×16: cabo fino, cabeça grossa
{"type": "taper", "points": [[2, 13], [13, 2]], "widths": [[0, 2], [0.45, 2.5], [0.8, 6], [1, 5]],
 "section": "lmd", "outline": "ok", "cap": "round"}
```

## Regras e comportamento
- Um pixel pertence à forma quando a distância do centro dele ao eixo é menor que a metade da largura naquele ponto. A
  distância é perpendicular ao eixo, em qualquer ângulo.
- Em eixos horizontais, verticais e a 45°, a silhueta é exatamente simétrica. Dois lados iguais sempre têm o mesmo
  número de pixels.
- Largura de um número par num eixo reto pede o eixo entre dois pixels (`7.5`). Fora disso, a largura é arredondada para o
  maior número simétrico que cabe.
- O lado da luz é o que aponta para o alto e a esquerda, decidido uma vez para a forma inteira.
- `outline` cobre os pixels da borda. Com 2 caracteres, o primeiro vai no lado da luz.
- Onde a forma tem 1 ou 2 pixels de largura, o contorno cede lugar ao tom do meio, para a ponta não virar só contorno.
- As larguras seguem uma curva que não passa dos valores escritos (sem barrigas inesperadas).
- `material` e `shading` não valem, como em `grid`. `mirror`, `erase`, `part` e `face` valem.

## Critérios de aceite
- [x] CA1 Eixos a 0°, 45° e 90° dão silhuetas simétricas, para larguras quaisquer (teste de propriedade).
- [x] CA2 A largura medida em cada ponto difere no máximo 1 pixel da pedida.
- [x] CA3 Um eixo curvo de 3 pontos dá uma forma contínua, sem buracos e sem pixels soltos.
- [x] CA4 A luz fica no alto e à esquerda em eixos nas oito direções; o contorno tem 1 pixel.
- [x] CA5 Pontos fora de ordem em `widths`, um só ponto no eixo ou largura negativa dão erro que diz o que corrigir.
- [x] CA6 O guia tem uma clava, um chifre e uma garrafa prontos, e eles geram sem avisos.

## Testes
Unit e propriedade em `core/compose/taper.py`; golden dos três exemplos do guia.

## Notas
- Decisão: uma forma nova, em vez de larguras em `band`. A `band` promete a seção exata em cada coluna; aqui a seção estica.
