# SPEC-041 — Peças de interface

- **Status:** Review
- **Fase:** 4
- **Depende de:** SPEC-022, SPEC-026, SPEC-036
- **Pacotes afetados:** `src/texture_gen/domain/` (`types.py`, `gui.py`, `spec.py`), `src/texture_gen/core/gui/`,
  `src/texture_gen/infra/exporter/kinds.py`, `src/texture_gen/application/drawing_guide.md`

## Contexto
Uma tela do jogo é feita de peças: painel, moldura, botão, espaço de item, barra, seta, ícone. Cada peça tem vários estados e
muitas precisam esticar sem deformar as bordas. A ferramenta desenha a imagem, mas trata tudo como item: contorno automático, 16×16 e
nenhuma noção de borda.

## Objetivo
O Claude desenha um conjunto de peças do mesmo estilo, vê cada uma no tamanho em que será usada e recebe as imagens com as
coordenadas prontas para o código.

## Escopo
- `kind='gui'`: várias peças numa spec, cada uma com tamanho, estados e bordas.
- Peças que esticam: em nove partes (cantos fixos), repetidas ou esticadas.
- Barras: fundo e preenchimento, com o sentido em que enchem.
- Uma folha com todas as peças, e um JSON com o lugar de cada uma.

## Fora de escopo
- Montar a tela inteira: SPEC-042.
- Código da tela, texto e cliques.
- Fontes de letra.

## Interface
```python
class Stretch(DomainModel):
    type: Literal["nine_slice", "tile", "stretch"]
    border: int | tuple[int, int, int, int] = 0      # esquerda, cima, direita, baixo

class GuiPiece(DomainModel):
    name: str                                        # "node", "mana_bar"
    size: tuple[int, int]
    layers: tuple[LayerSpec, ...]
    states: dict[str, tuple[LayerSpec, ...]] = {}    # "hover": camadas por cima, ou outro desenho
    replace: tuple[str, ...] = ()                    # estados que não partem do desenho normal
    stretch: Stretch | None = None
    fill: Literal["right", "left", "up", "down"] | None = None    # barra: estado "full" por cima
    show_at: tuple[tuple[int, int], ...] = ()        # tamanhos a mostrar na prévia

class GuiSpec(DomainModel):
    pieces: tuple[GuiPiece, ...]
    sheet: tuple[int, int] | None = None             # null: a menor que serve, em potência de 2
```
Resultado: `<name>.png` e `<name>.gui.json`:
```jsonc
{"format": 1, "sheet": [64, 64],
 "pieces": {"node": {"size": [26, 26], "at": {"normal": [0, 0], "hover": [27, 0]}},
            "panel": {"size": [32, 32], "at": {"normal": [0, 27]},
                      "stretch": {"type": "nine_slice", "border": [6, 6, 6, 6]}}}}   // barra: "fill": "right"
```

## Regras e comportamento
- Sem contorno, `tiling` nem limpeza de pixels automáticos: a peça sai como foi escrita. A `legend` é uma só para todas, para o
  conjunto combinar.
- **Nove partes:** os cantos nunca mudam; as bordas e o meio **repetem**, como no jogo. `border` que não deixa meio (os dois lados somam a peça toda): erro.
  Se a borda tem um desenho que não encontra par ao repetir, aviso com a linha ou a coluna.
- `show_at` menor que os cantos somados: erro.
- **Barra:** `full` tem o mesmo tamanho do fundo. A prévia mostra vazia, 25%, 50%, 75% e cheia.
- Folha automática até 256×256, o tamanho que o desenho de telas do 1.20.1 supõe. Maior: aviso de que o código precisa informar o
  tamanho.
- Cada peça ocupa lugar próprio, na ordem da spec. Acrescentar uma peça **no fim** não muda o lugar das outras, enquanto a folha não
  crescer. Com 1 pixel vazio entre
  todos os desenhos, também entre os estados.
- Estados que só diferem na cor (mesma forma e mesma claridade), ou iguais: aviso. Quem não distingue cores não vê a diferença; vale mudar também a forma.
- `compose.layers` fica vazio: cada peça tem as suas `layers`. As `edits` valem na folha, com as coordenadas dela.
- A prévia mostra todas as peças com a mesma ampliação, para as proporções serem as reais.
- **Export:**
  - 1.20.1: `textures/gui/<name>.png` e o JSON das coordenadas em `gui_sheets/<name>.json`, que o jogo ignora e o mod lê.
  - Versões com imagens separadas (SPEC-036): `textures/gui/sprites/<name>/<peça>.png`, com o `.mcmeta` de `scaling`.
    Um estado é `<peça>_<estado>.png`.
- `mode='vanilla'` aceita `gui/...`, para partir de uma folha do jogo ou mostrar uma ao lado.
- O guia ganha uma parte curta: luz de cima e da esquerda, borda de 1 pixel, painel com pouco contraste para o texto se ler, e
  tamanhos usuais do jogo. Sem temas prontos.

## Critérios de aceite
- [x] CA1 As coordenadas do JSON recortam da folha exatamente cada peça e estado.
- [x] CA2 Uma peça em nove partes, em qualquer tamanho a partir dos cantos somados, mantém os cantos iguais pixel a pixel (propriedade).
- [x] CA3 Acrescentar uma peça no fim mantém o lugar das anteriores.
- [x] CA4 A barra em cada sentido mostra a parte certa em 0%, 50% e 100%.
- [x] CA5 O export do 1.20.1 e o de uma versão com imagens separadas mostram a mesma peça.
- [x] CA6 Borda grande demais, estado desconhecido em `replace` e folha pequena demais dão erro que diz o que mudar.
- [ ] CA7 (manual) Um painel, um botão com três estados e uma barra aparecem certos numa tela do jogo.

## Testes
Unit e propriedade (nove partes, folha), integração do export, golden da prévia.

## Notas
- Conferido: o 1.20.1 não tem `textures/gui/sprites`; quase todas as folhas são 256×256, e `villager2` é 512×256. O 26.4.1 tem 578
  imagens separadas.
- No 1.20.1, quem estica em nove partes é o código. As bordas vão no JSON para ele não precisar repetir os números.
