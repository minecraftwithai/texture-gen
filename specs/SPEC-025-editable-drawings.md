# SPEC-025 — Importar pixel art e editar desenhos prontos

- **Status:** Review
- **Fase:** 3
- **Depende de:** SPEC-016, SPEC-022
- **Pacotes afetados:** `src/texture_gen/domain/` (`sprite.py`, `compose.py`), `src/texture_gen/core/sprite/`,
  `src/texture_gen/application/` (`service.py`, `drawing_guide.md`), `src/texture_gen/adapters/mcp/server.py`

## Contexto
Ao refazer a clava do ogro a partir de uma imagem, o usuário recusou três versões. A imagem já era pixel art, mas a
ferramenta só sabe reduzir fotos (`convert_image`) ou separar grupos de cor (`analyze_reference`). O desenho fiel só saiu
com um script de fora, que quem usa o Chat não tem. Depois, para "deixar reto", o Claude redesenhou tudo do zero e perdeu
a fidelidade: não havia como corrigir só a inclinação. Também não dá para partir de um item do jogo, porque o Claude vê a
imagem dele, mas não os pixels.

## Objetivo
O Claude parte de um desenho pronto (uma imagem em pixel art ou uma textura do jogo), com os pixels exatos, e o edita sem
copiar as linhas à mão.

## Escopo
- Tool `import_pixel_art`: acha a grade da imagem e devolve cada desenho dela como linhas e legenda.
- `get_vanilla_texture` devolve também `rows` e `legend` de blocos e itens.
- Nova forma `sprite` em `LayerSpec.shape`: um desenho importado ou do jogo, citado pelo nome, com recorte, `straighten`,
  espelho, giro, posição e troca de cores.
- Guia e instruções do MCP: imagem em pixel art se importa, não se redesenha.

## Fora de escopo
- Fotos e ilustrações: continuam em `analyze_reference` e `convert_image`.
- Giros que não sejam de 90° e redimensionamento: borram ou quebram a pixel art.
- Ler imagens coladas no Chat: o servidor só lê arquivos do computador. O Claude pede o caminho do arquivo.
- Copiar uma textura do jogo sem mudar nada: use `vanilla`.

## Interface
```python
class Sprite(DomainModel):            # <workdir>/_sprites/<name>.json
    name: str
    rows: tuple[str, ...]
    legend: dict[LegendKey, Color]

class SpriteShape(DomainModel):       # LayerSpec.shape
    type: Literal["sprite"]
    name: str                         # 'club_1' (importado) ou 'item/mace' (do jogo)
    box: Area | None = None           # só este recorte [x, y, largura, altura]
    straighten: bool = False          # leva o eixo do desenho para 45°
    flip: Literal["none", "x", "y"] = "none"
    rotate: Literal[0, 90, 180, 270] = 0          # horário
    x: int | None = None              # null: centralizado
    y: int | None = None
    colors: dict[LegendKey, Color] = {}           # troca cores da legenda do desenho

class TextureService:
    def import_pixel_art(self, image: Path, name: str, kind: TextureKind = ITEM,
                         colors: int | None = None, pixels: int | None = None) -> SpriteImport: ...
```

## Regras e comportamento
**Importar**
- O fundo é removido como em `reference` (alfa ou cor da borda). Desenhos separados por um vão largo viram sprites
  diferentes, `<name>_1`, `<name>_2`..., da esquerda para a direita; pedaços próximos ficam juntos. Um só desenho: `<name>`.
- O tamanho do pixel é medido em cada desenho pelas mudanças de cor. As linhas da grade podem ter espaçamento irregular
  (comum em imagens feitas por IA): cada corte vai para a mudança mais próxima.
- `pixels` força quantos pixels tem o lado maior, quando a medida sai errada.
- Imagem que já está no tamanho real (lado ≤ 64) ou ampliada por um número inteiro sai com as cores exatas.
- Em `block`, a imagem inteira é um desenho só, com o fundo.
- A cor de cada pixel é a mediana do miolo da célula; as cores são agrupadas em no máximo `colors`
  (padrão: 20 quando os pixels foram medidos).
- Caracteres da legenda: do tom mais escuro (`a`) ao mais claro.
- Imagem sem grade reconhecível, ou desenho com mais de 64 pixels: erro que indica `analyze_reference` ou `pixels`.
- A resposta traz linhas, legenda e uma folha com a imagem ao lado do desenho lido.

**Camada `sprite`**
- Ordem: recorte, cores, `straighten`, espelho, giro, posição.
- `straighten`: mede o eixo principal e desloca colunas (ou linhas) inteiras até ele ficar a 45°. Nenhuma cor nova aparece
  e nenhum pixel some. Em desenho sem eixo claro (redondo, na horizontal ou na vertical): erro.
- `material` e `shading` não valem, como em `grid`. `erase`, `mirror`, `part` e `face` valem.
- Antes de gerar, o serviço troca cada `sprite` por uma `grid` com as mesmas linhas e soma as cores à `legend`. A spec
  salva não depende do arquivo importado nem do jogo.
- Nome desconhecido: erro com os nomes disponíveis.

## Critérios de aceite
- [x] CA1 Pixel art ampliada por fator inteiro, fracionário e com linhas irregulares e ruído volta com os mesmos pixels.
- [x] CA2 Uma imagem com dois desenhos vira dois sprites; pedaços soltos perto de um deles ficam com ele.
- [x] CA3 Foto ou degradê dá erro claro, e `pixels` força o tamanho.
- [x] CA4 `sprite` aplica recorte, espelho, giro, posição e cores na ordem da SPEC.
- [x] CA5 `straighten` leva um eixo inclinado a 45° (± 2°), sem criar cores nem perder pixels.
- [x] CA6 A spec salva reproduz a textura byte a byte sem o arquivo do sprite.
- [x] CA7 `get_vanilla_texture` devolve linhas que, desenhadas, dão a textura do jogo.
- [ ] CA8 A clava do ogro, importada da imagem do usuário, é aprovada por ele (revisão visual).

## Testes
Unit (grade, separação, transformações, expansão), propriedade (ampliar e importar devolve o original; transformações
preservam a contagem de cores), integração (serviço e MCP). Imagens dos testes geradas por código.

## Notas
- Decisão: citar o desenho pelo nome, e não devolver só o texto. Copiar 32 linhas de 32 caracteres a cada ajuste é lento e
  é onde o Claude erra.
- Decisão: `sprite` vira `grid` antes do pipeline. A pintura, a prévia e a validação não mudam.
- **Implementação** (2026-12-30): a "clareza" da grade compara as mudanças de cor que caem nas linhas com o que cairia por
  acaso. Fotos e degradês de teste dão até 0,07 e pixel art irregular e com ruído, de 0,34 para cima; o corte é 0,2. A
  imagem do usuário deu 0,55 e 0,37 (ver abaixo).
- As linhas da grade atravessam o desenho todo. Em imagens de IA, pedaços soltos podem estar fora dessa grade e perder uma
  coluna da borda (visto numa lasca da clava quebrada): corrige-se com uma `grid` por cima.
- 2026-12-30: a medida passou a descartar grades cujas células não têm, em média, o tamanho procurado (linhas puladas). A
  clava do usuário saiu com 32×34 em vez de 30×32, com a clareza de 0,55 para 0,69, e a quebrada de 0,37 para 0,55: o cabo e
  as lascas ganharam as linhas que faltavam. `pixels: 32` dá a versão que cabe em 32×32.
- `straighten` corrige a inclinação, não uma curva. Falta a revisão do usuário (CA8).
