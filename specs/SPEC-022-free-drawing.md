# SPEC-022 — Desenho livre em grade e fim dos geradores procedurais

- **Status:** Review (falta o CA12, manual)
- **Fase:** 3
- **Depende de:** SPEC-018, SPEC-019, SPEC-020, SPEC-011, SPEC-013
- **Substitui:** SPEC-005 (geradores procedurais) e SPEC-006 (formas de item)
- **Pacotes afetados:** `src/texture_gen/domain/` (`compose.py`, `spec.py`, `types.py`, `catalog.py`, `generators.py`),
  `src/texture_gen/core/` (`compose/`, `generators/`, `shapes/`, novo `noise.py`), `src/texture_gen/pipeline/`,
  `src/texture_gen/application/`, `src/texture_gen/adapters/mcp/server.py`

## Contexto
A proposta da ferramenta é a IA criar texturas parecidas com o que o usuário descreve, com uma imagem ou com o
Minecraft. O modo `describe` não faz isso: o Claude só escolhe parâmetros e um ruído aleatório desenha.

- Só há dois geradores (`stone` e `ore`), e item em `describe` sempre falha (SPEC-006 nunca foi feita).
- Forma e posição não podem ser pedidas. Nem a cor é garantida: um minério `#b3283a` (rubi) sai com brilhos laranja,
  por causa do *hue shift* da rampa.
- O `PLAN.md` §1.1 parte da ideia de que o Claude é ruim em desenhar pixel por pixel. O projeto spriteforge mostra
  outro caminho: o Claude escreve o desenho como uma **grade de texto** (1 caractere = 1 pixel), renderiza, olha a
  prévia e corrige.

O `compose` (SPEC-018) já é aberto, mas atrapalha quem quer desenhar pixels:

| Problema | Medida (2026-12-29) |
|---|---|
| Pixels só por coordenada | O mesmo desenho de 21×24: 528 caracteres em grade, 3.459 em JSON |
| Retoques ligados por padrão | Num tijolo 16×16 desenhado à mão, 49 dos 256 pixels mudaram e os brilhos sumiram |
| Não há cor exata garantida | `#ffc4c4` sai `#dca3a4` (a rampa limita a luminosidade) |
| Bloco com uma face só | `faces` (topo, lado...) só existe em `describe` |
| `patch_texture` não altera a spec | A correção some ao gerar de novo pelo `.spec.json` |
| `.spec.json` não reproduz sempre os bytes | 3 pixels mudaram: o contorno desempata pela ordem dos materiais, e o arquivo ordena as chaves |

## Objetivo
O `compose` aceita camadas desenhadas em grade, com cores exatas e sem retoque automático, em itens, blocos (com faces
diferentes) e mobs. O modo `describe` e os geradores deixam de existir.

## Escopo

### 1. Camada em grade
- Nova forma `grid` em `LayerSpec.shape`: `{type: "grid", rows: ["..aa..", ...], x: 0, y: 0}`.
- Nova `ComposeSpec.legend`: diz o que cada caractere pinta. O valor é uma destas opções:
  - `"#rrggbb"`: a cor **exata**;
  - `"ref:N"`: a cor do grupo N da imagem de referência (exige `compose.reference`);
  - o nome de um material de `materials`: o pixel usa o desenho do material (ex.: a pedra vanilla).
- `.` não pinta: o que está nas camadas de baixo aparece.
- Grade, formas e materiais podem ser misturados, em qualquer ordem de camadas.
- Vale também com `part`/`face`/`cube` (SPEC-020): a grade usa as coordenadas da face.

### 2. Cor exata em materiais
- `MaterialSpec.shades` aceita `1`: um tom só, igual a `color`, sem passar pela rampa. Com `emissive: true`, serve para
  olhos que brilham na cor exata.
- `materials` pode ficar vazio quando a `legend` só tem cores.

### 3. Retoques só quando pedidos
- `post.remove_orphans` passa a aceitar `"auto"` (novo padrão). Os `"auto"` de `tiling`, `outline` e `remove_orphans`
  resolvem para **desligado** quando o `compose` tem ao menos uma camada `grid`. Sem grade, tudo fica como hoje.
- Um valor explícito na spec sempre vale. As regras de validação continuam avisando (órfãos, emenda), e o Claude decide.

### 4. Faces de bloco no `compose`
- `ComposeSpec.faces: dict[Face, camadas]`, alternativa a `layers`, só para `kind='block'`. Materiais e legenda são
  compartilhados entre as faces.
- `TextureSpec.faces` sai.

### 5. Correções que ficam
- `TextureSpec.edits`: edições de pixel por face, aplicadas depois do pós-processamento, em qualquer modo.
- `patch_texture` acrescenta as edições a `edits` e grava o `.spec.json`.
- O `.spec.json` preserva a ordem dos materiais (deixa de ordenar as chaves).

### 6. Guia de desenho
- Nova tool `get_drawing_guide`: guia de arte em Markdown, adaptado do guia do spriteforge ao Minecraft. Conteúdo:
  ficha de estilo; silhueta → volume → detalhes; rampas; luz de cima à esquerda; densidade de detalhe em 16×16; blocos
  que emendam; erros comuns; um exemplo completo de item, de bloco e de face de mob.
- As instruções do MCP passam a recomendar, para coisas novas: olhar 1 ou 2 texturas vanilla parecidas
  (`get_vanilla_texture`) → desenhar em grade → **olhar a prévia** → corrigir a grade. Formas e materiais ficam
  como apoio (fundos, preenchimento de mobs).
- O limite de "no máximo ~3 rodadas" sai: o Claude repete enquanto vê algo a corrigir.

### 7. Remoções
- `Mode.DESCRIBE`, `FaceSpec`, `ShapeSpec` e `TextureSpec.shape`.
- `domain/generators.py`, `GeneratorInfo` e `TextureService.generators()`.
- Tool `list_generators`.
- Etapas `Generate` e `RasterizeShape`, e `face_rng`.
- `core/generators/` (`stone`, `ore`, `registry`, `common`) e `core/shapes/`.
- Goldens e testes dos geradores. Testes gerais que usam `describe` só como exemplo migram para `compose`.

`fbm` e `value_noise` **ficam**, em `core/noise.py`: o material `pattern='noise'` depende deles.

### 8. Documentação
- `PLAN.md` (premissa do §1.1, modos, estrutura e tools), `README.md` e `CLAUDE.md` (regra sobre novos geradores).
- SPEC-005 e SPEC-006 recebem o status `Superseded` (novo, no índice), com link para esta. SPEC-012 e SPEC-014 deixam
  de citar geradores e templates de item.

## Fora de escopo
- Modo `vanilla`, moldes de mob, `.bbmodel` e prévia 3D: não mudam.
- Transformar uma imagem ou uma textura vanilla em grade editável (o `from-image` do spriteforge): SPEC seguinte.
- Animação (`.mcmeta`), transparência parcial (vidro, água) e tamanhos além de 16/32/64.
- Ler ou gravar arquivos `.sprite`.

## Interface
```python
# domain/compose.py
class Grid(DomainModel):
    type: Literal["grid"] = "grid"
    rows: tuple[str, ...]      # >= 1, todas com a mesma largura
    x: int = 0                 # canto superior esquerdo na tela (ou na face)
    y: int = 0

type LegendKey = str           # 1 caractere ASCII visível, exceto "." e espaço
type LegendValue = Color | RefColor | MaterialName

class MaterialSpec(DomainModel):
    shades: int = 4            # 1..8; 1 = a cor exata

class ComposeSpec(DomainModel):
    legend: dict[LegendKey, LegendValue] = {}
    materials: dict[MaterialName, MaterialSpec] = {}
    layers: tuple[LayerSpec, ...] = ()
    faces: dict[Face, tuple[LayerSpec, ...]] = {}   # exatamente um entre layers e faces

# domain/spec.py
class PostSpec(DomainModel):
    remove_orphans: bool | Literal["auto"] = "auto"

class TextureSpec(DomainModel):
    edits: dict[Face, tuple[PixelEdit, ...]] = {}

# core/noise.py
def value_noise(size, cells, rng) -> FloatGrid
def fbm(size, cells, octaves, persistence, rng) -> FloatGrid

# application/service.py
def drawing_guide(self) -> str
```

Exemplo (gema 8×8 centrada num item 16×16):
```json
{
  "name": "ruby", "kind": "item", "mode": "compose",
  "compose": {
    "legend": {"k": "#4a0f1c", "d": "#8a1c30", "b": "#b3283a", "l": "#e0586a", "w": "#ffc4c4"},
    "layers": [{"shape": {"type": "grid", "x": 4, "y": 4, "rows": [
      "..kkkk..",
      ".klwlbk.",
      "klwlbbdk",
      "kllbbbdk",
      "klbbbddk",
      "kbbbdddk",
      ".kbdddk.",
      "..kkkk.."
    ]}}]
  }
}
```

## Regras e comportamento

**Grade**
- Linhas de larguras diferentes são **erro**, não são completadas: contar errado é a falha mais provável de quem
  escreve a grade, e completar em silêncio a esconderia. A mensagem lista todas as linhas erradas
  (`rows[6] has 7 characters, expected 8`).
- Caractere fora da `legend`: erro com linha, coluna e os caracteres disponíveis.
- Grade que passa da tela, ou da face escolhida: erro com os dois tamanhos. Com `face='all'`, em que as faces têm
  tamanhos diferentes, a grade é recortada em cada uma.
- Camada `grid` não aceita `material` nem `shading` diferente de `flat` (a legenda e o desenho já dizem isso).
- `erase: true` com grade apaga onde o caractere não é `.`; nesse caso os caracteres não precisam estar na legenda.
- `mirror` pinta também o desenho espelhado na tela ou na face; onde os dois se cruzam, vale o original.
- Grade só com `.`: erro, como toda camada que não cobre nenhum pixel.

**Legenda e cores**
- Uma cor da legenda (`#rrggbb` ou `ref:N`) é tratada como material de um tom: entra na paleta resolvida e sai com os
  mesmos bytes. Precisa ser opaca.
- `ref:N` e nomes de material inexistentes: erro que lista os válidos, como já acontece nos materiais.
- Entrada da legenda sem uso não é erro.
- Preto e branco puros são aceitos na legenda (pedido explícito, conforme o `CLAUDE.md`); a regra
  `PURE_BLACK_OUTLINE` continua avisando.

**Faces**
- Exige `all`, ou `top` e `side`, com as mesmas faces substitutas de hoje. O `.spec.json`, os arquivos
  `<nome>_<face>.png` e a prévia do cubo seguem as faces declaradas.
- O padrão `noise` de um material é o mesmo em todas as faces (o rng depende do seed e do nome do material).
- `compose.faces` com item ou entidade: erro. `compose.reference` e `region` funcionam em cada face.

**Edições**
- Etapa `ApplyEdits`, entre o pós-processamento e a validação. Na ordem escrita, a última edição de um pixel vale.
- Uma face que a textura não tem, ou um pixel fora da tela: erro.
- As edições não alteram `<nome>_emissive.png` (como hoje no `patch_texture`).
- Enviar uma spec nova sem `edits` descarta as correções; as instruções do MCP dizem isso.

**Compatibilidade**
- `mode='describe'` falha com uma mensagem que aponta o caminho novo: `mode='describe' was removed (SPEC-022): draw it
  with mode='compose' (a 'grid' layer), or recolor a game texture with mode='vanilla'`.
- PNGs já gerados por `describe` continuam válidos, mas seu `.spec.json` não gera mais nem aceita `patch_texture`.
- Specs salvas de `compose` e `vanilla` continuam funcionando: os `auto` já foram gravados com o valor resolvido.
- `reference`/`convert_image` e os presets de paleta não mudam.

## Critérios de aceite
- [x] CA1 Uma grade com legenda de cores sai pixel a pixel igual ao escrito, em 16, 32 e 64, para qualquer cor opaca
  (inclusive `#ffc4c4`, preto e branco), sem nenhuma opção em `post`.
- [x] CA2 Erros de grade acionáveis: larguras diferentes (lista todas), caractere desconhecido (linha e coluna),
  grade maior que a tela ou a face, `material` ou `shading` junto com `grid`, grade vazia.
- [x] CA3 A legenda aceita material (com padrão vanilla) e `ref:N`; grade e formas se combinam na ordem das camadas;
  `mirror` e `erase` funcionam com grade.
- [x] CA4 `shades=1` pinta a cor exata e, com `emissive`, ela aparece igual em `<nome>_emissive.png`.
- [x] CA5 Os `auto` de `post` desligam com grade e ficam como hoje sem ela; um valor explícito prevalece nos dois casos.
  Os goldens de `compose` e de entidade não mudam.
- [x] CA6 Bloco com `compose.faces` (`top`, `side`, `bottom`) grava um PNG por face e a prévia mostra o cubo certo.
- [x] CA7 Grade numa face de mob (`part` + `face`) pinta só aquela face, em molde vanilla e em molde novo.
- [x] CA8 `patch_texture` → gerar de novo pelo `.spec.json` devolve os mesmos bytes, com a correção.
- [x] CA9 O `.spec.json` reproduz os bytes com materiais fora de ordem alfabética e contorno `darken_base`
  (regressão do desempate).
- [x] CA10 `describe` e `list_generators` não existem mais no schema nem no MCP; `mode='describe'` dá a mensagem acima;
  não resta import de `core.generators`. O material `noise` gera os mesmos bytes de antes.
- [x] CA11 `get_drawing_guide` devolve o guia, e todo exemplo de spec do guia e das instruções valida e gera sem erros.
- [ ] CA12 (manual, dev) Numa sessão nova do Claude com o MCP, revisar visualmente, com o usuário: "minério de rubi",
  "espada de obsidiana com cabo dourado", "bloco de grama roxa" (topo e lado) e um item a partir de imagem. Registrar
  prompts e resultados no PR. Cada um precisa ser reconhecível e seguir a descrição.

## Testes
Unit (domínio, grade, legenda, resolução dos `auto`, edições), propriedade (Hypothesis: grade aleatória → mesma imagem;
determinismo; ida e volta do `.spec.json`), pipeline, integração (service e MCP) e golden (um item, um bloco com faces e
um mob em grade, revisados visualmente).

## Notas
- **Ordem sugerida**, um commit por passo e testes verdes em cada um: grade e legenda → `auto` → faces → edições e
  `.spec.json` → guia e instruções → remoções. Remover por último evita ficar sem bloco de várias faces no meio.
- Decisão: grade **dentro do `compose`**, e não um modo novo. Assim ela funciona com materiais vanilla, imagem de
  referência e mobs sem duplicar o pipeline.
- Decisão: grade como lista de linhas, e não um texto com quebras: em JSON fica legível, e o erro aponta a linha.
- Decisão: preservar a ordem no `.spec.json` em vez de mudar o desempate do contorno, para não alterar texturas e goldens
  existentes. A nota da SPEC-018 que diz que o `.spec.json` ordena as chaves deixa de valer; o report (SPEC-008) segue com
  chaves ordenadas.
- Alternativa descartada: criar mais geradores (terra, madeira, grama...). Cada um cobriria só um tipo de bloco e manteria
  o desenho fora do controle do Claude.
- Alternativa descartada: usar o spriteforge como dependência. São poucos trechos de código em comum, e aqui a grade
  precisa conhecer faces, moldes e materiais.
- **Implementação** (2026-12-29):
  - Specs antigas guardam `"faces": {}` e `"shape": null` na raiz. Esses campos vazios são ignorados ao carregar;
    preenchidos, dão a mensagem do `describe`.
  - `NOT_SEAMLESS` é erro nos blocos sem grade e **aviso** nos desenhados em grade, inclusive com `tiling='none'`
    explícito: depois de resolvida, a spec não distingue os dois casos.
  - `outline='darken_base'` não escurece uma cor exata da legenda, que não tem rampa. O contorno deve ser desenhado na
    grade, ou pedido com `outline='single'`.
  - Os exemplos do guia rodam nos testes com uma pedra vanilla sintética; com a do jogo, só no CA12.
