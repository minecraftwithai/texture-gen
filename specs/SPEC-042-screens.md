# SPEC-042 — Telas montadas

- **Status:** Review
- **Fase:** 4
- **Depende de:** SPEC-041
- **Pacotes afetados:** `src/texture_gen/domain/screen.py`, `src/texture_gen/core/screen/`,
  `src/texture_gen/application/service.py`, `src/texture_gen/adapters/mcp/server.py`

## Contexto
Peças bonitas sozinhas podem dar uma tela ruim: texto que não cabe, ícones apertados, linhas que se cruzam. Só se descobre isso
depois de escrever o código e abrir o jogo.

## Objetivo
O Claude monta a tela com as peças, vê como fica no jogo e entrega a posição de cada coisa para o código. Serve para árvore de
habilidades, barra na tela, livro, baú ou qualquer outra.

## Escopo
- `ScreenSpec`: elementos com posição, uns dentro dos outros.
- Elementos: peça, texto, ícone, linha, barra e grade de espaços.
- Vista: o tamanho da janela e a escala da interface, com um fundo neutro ou do jogo.
- Telas maiores que a janela, com a parte visível marcada (árvore que rola).
- Tool MCP `preview_screen`. O resultado é uma imagem e um `<name>.screen.json`.

## Fora de escopo
- Código da tela, animação e cliques.
- Decidir a posição dos elementos: o Claude escolhe.
- Conteúdo: quais habilidades existem, o que custam e o que exigem é do mod.

## Interface
```python
class Element(DomainModel):
    id: str
    type: Literal["piece", "text", "icon", "line", "bar", "slots", "group"]
    at: tuple[int, int] = (0, 0)
    anchor: Literal["top_left", "top", "top_right", "left", "center", "right",
                    "bottom_left", "bottom", "bottom_right"] = "top_left"
    size: tuple[int, int] | None = None
    piece: str | None = None                 # "magi_gui/node"
    state: str = "normal"
    texture: str | None = None               # ícone: gerado aqui ou do jogo, "item/apple"
    text: str | None = None
    color: Color | None = None
    shadow: bool = True
    wrap: int | None = None                  # largura em que o texto quebra
    value: float | None = None               # barra, de 0 a 1
    link: tuple[str, str] | None = None      # linha: do elemento, até o elemento
    route: Literal["straight", "elbow"] = "elbow"
    thickness: int = 2                       # linha
    grid: tuple[int, int] | None = None      # espaços: colunas e linhas, a cada 18 pixels
    fixed: bool = False                      # com canvas: fica na janela enquanto o resto rola
    children: tuple["Element", ...] = ()

class ScreenSpec(DomainModel):
    name: str
    window: tuple[int, int] = (427, 240)     # em pixels da interface
    canvas: tuple[int, int] | None = None    # conteúdo que rola; null: a janela
    scroll: tuple[int, int] = (0, 0)
    background: Literal["dim", "dark", "light", "world"] = "dim"
    elements: tuple[Element, ...]

def preview_screen(self, screen: ScreenSpec | str, overrides: Mapping[str, Override] | None) -> ScreenResult: ...
```

## Regras e comportamento
- `at` é medido do `anchor` do pai, ou da janela, até o **mesmo** ponto do elemento: `center` com `[0, 0]` fica no meio. Um grupo
  sem `size` tem o tamanho dos filhos.
- A ordem da lista é a ordem do desenho; `line` fica atrás dos elementos que liga.
- **Texto:** com a fonte do jogo instalado, com a largura de cada letra e acentos. Sem o jogo: erro que diz como baixar. O jogo não
  corta texto sozinho, então a prévia também não corta.
- **Avisos**, com o `id` do elemento:
  - texto maior que a peça em que está, ou com pouco contraste;
  - elementos que se cobrem sem um ser filho do outro;
  - linha que passa por cima de um elemento que ela não liga;
  - elemento fora da janela, ou fora do conteúdo que rola;
  - a tela não cabe em 320×240, o menor tamanho em que o jogo desenha a interface.
- Ícones com o tamanho do arquivo. Itens são 16×16, e um ícone de 32 aparece reduzido, com aviso.
- `world` é um fundo simples de céu e chão, para telas que ficam por cima do jogo. Ele não usa imagem do jogador.
- A prévia mostra a tela na escala 1 e ampliada. Com `canvas`, mostra também o conteúdo inteiro com a janela marcada.
- **`<name>.screen.json`:** cada elemento, com posição e tamanho já calculados, e os textos. `export_texture` o grava em
  `gui_screens/<name>.json`, que o jogo ignora e o mod pode ler.
- A mesma tela pode ser vista em outro estado sem reescrever: `overrides` em `preview_screen` troca `state`, `text` ou `value` por `id`.
  Basta o `name` de uma tela já feita. O arquivo com as posições não muda.
- O nome da tela não pode ser o de uma textura. O arquivo tem o campo `format` (1), e guarda também `anchor` e `at`, para o código
  refazer a conta em outra janela.

## Critérios de aceite
- [x] CA1 As nove âncoras e os grupos aninhados dão as posições de contas feitas à mão, em duas janelas diferentes.
- [x] CA2 A largura dos textos é igual à do jogo para letras, números, acentos e espaço.
- [x] CA3 Cada aviso aparece no seu caso e não aparece numa tela correta.
- [x] CA4 Linhas retas e em cotovelo ligam o centro das bordas mais próximas.
- [x] CA5 As posições no JSON são as mesmas da imagem.
- [x] CA6 Uma árvore de 40 nós, com rolagem, é desenhada em menos de 3 s.
- [x] CA7 `overrides` com `id` que não existe dá erro que lista os parecidos.
- [ ] CA8 (manual) No Chat, uma árvore de habilidades com quatro estados e uma barra de poderes ficam legíveis em até três tentativas.
- [ ] CA9 (manual) A mesma tela, escrita em código a partir do JSON, fica igual à prévia.

## Testes
Unit do posicionamento e das linhas, golden de duas telas, integração do MCP. Testes de texto pulados sem o jogo.

## Notas
- 427×240 é a tela de 1280×720 na escala 3. Na escala automática, o jogo nunca usa menos de 320×240.
- A fonte vem do jogo instalado e nunca entra no repositório.
- O arquivo diz só **onde** as coisas ficam. O que cada nó faz mora no mod ou na biblioteca dele.
