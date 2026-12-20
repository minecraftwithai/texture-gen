# SPEC-017 — Mobs, fase 1: recolorir texturas de entidade vanilla

- **Status:** Review
- **Fase:** 3
- **Depende de:** SPEC-016 (base vanilla), SPEC-008, SPEC-009, SPEC-011, SPEC-013
- **Pacotes afetados:** `src/texture_gen/domain/` (`types.py`, `spec.py`, `vanilla.py`),
  `src/texture_gen/infra/vanilla.py`, `src/texture_gen/core/vanilla/recolor.py`,
  `src/texture_gen/core/preview/sheet.py`, `src/texture_gen/core/validation/` (`builtin.py`, `thresholds.py`),
  `src/texture_gen/pipeline/` (`builders.py`, `stages.py`), `src/texture_gen/application/service.py`,
  `src/texture_gen/adapters/mcp/server.py`

## Contexto
O PLAN deixa mobs fora da v1 (§1.5) e prevê para depois o "atlas UV a partir de `.bbmodel`" (§9). Criar um mob do
zero exige saber a geometria do modelo (as caixas e onde cada face cai na textura). Essa geometria **não está no
`.jar`**: os modelos de entidade vanilla ficam no código Java do jogo (o 26.4.1 não tem nenhum modelo de entidade em
JSON). É um trabalho grande, dividido em fases:

| Fase | O que entrega | SPEC |
|---|---|---|
| **1** | Variantes de mobs existentes: recolorir texturas `entity/` do jogo; prévia do atlas com grade | **017 (esta)** |
| 2 | Geometria (moldes humanoide/quadrúpede + import `.bbmodel`), máscara de regiões UV, luz por face, validação por região, prévia 3D | futura |
| 3 | Mob do zero por partes (modo `describe`), export para o mod (textura, ovo, `lang`, `.bbmodel`) | futura (com a SPEC-010) |

A fase 1 aproveita quase tudo da SPEC-016: o `.jar` do usuário já tem as texturas de entidade (746 no 26.4.1; zumbi
64×64, creeper/aranha/slime 64×32) e a recoloração em OKLab já mantém o desenho, o alfa e os tons. O que impede hoje:
`TextureKind` só tem `item`/`block`, `size` é quadrado (16/32/64), `VanillaSpec.texture` só aceita `block/` e `item/`,
e a prévia, a validação e o pós-processamento assumem item ou bloco.

Os ovos de spawn já funcionam: cada mob tem o próprio `item/<mob>_spawn_egg`, recolorido com o modo vanilla de item.

## Objetivo
Gerar a textura de uma **variante de mob** a partir da textura vanilla de uma entidade (ex.: "zumbi de rubi" a partir
de `entity/zombie/zombie`), com o desenho idêntico e as cores trocadas por regra, e uma prévia em que o Claude enxerga
o atlas inteiro com coordenadas, para escolher o que recolorir e corrigir pixels.

## Escopo
- **Domínio**
  - `TextureKind.ENTITY = "entity"`.
  - `TextureSpec`: com `kind='entity'`, só `mode='vanilla'` é aceito nesta SPEC. `describe`/`reference` → erro de
    validação que diz "entidades só no modo vanilla por enquanto (SPEC-017); mob do zero chega na fase 2/3".
  - Tamanho: com `kind='entity'`, a textura **mantém o tamanho do vanilla** (largura × altura, não precisa ser
    quadrada). `size` é ignorado para entidades e não aparece como requisito no erro (D1, aprovada).
  - `domain/vanilla.py`: `TEXTURE_PATTERN` passa a aceitar `entity/` (ex.: `entity/zombie/zombie`,
    `entity/cow/cow_cold`). O prefixo tem de bater com `kind`: `entity/` ↔ `kind='entity'`; `block/` e `item/` com
    `kind='entity'` (ou `entity/` com `item`/`block`) → erro que diz qual `kind` usar. `base` segue a mesma regra.
  - `RecolorSpec.area: (x, y, width, height) | None = None` (D2, aprovada): retângulo, em pixels da textura, que limita a
    regra. É a ponte até a máscara por região da fase 2: o Claude lê as coordenadas na prévia e recolore, por
    exemplo, só a camisa. Fora da textura ou com lado 0 → erro com o tamanho da textura. Vale para todos os `kind`.
- **Infra** (`infra/vanilla.py`): `list_textures(kind=...)` aceita `"entity"`; `read_texture` lê `entity/...` como
  qualquer outra textura (texturas de entidade não são animadas; sem tratamento especial).
- **Recolorir** (`core/vanilla/recolor.py`)
  - `area` restringe os candidatos da regra ao retângulo (depois do `base` e antes da seleção por cor).
  - Candidatos: pixels com **alfa > 0** (hoje: alfa ≥ 128, `_OPAQUE_MIN`), para que partes semitransparentes (camada
    externa do slime, asas) também mudem de cor. O alfa de cada pixel continua igual (D3, aprovada).
- **Pipeline**: `vanilla+entity` = `LoadVanilla → Recolor → Validate → RenderPreview`, como item/bloco.
  `LoadVanilla` não compara o tamanho com `spec.size` quando `kind='entity'`. Nada de pós-processamento (contorno,
  luz, órfãos, tiling): mudaria o desenho e não faz sentido num atlas.
- **Validação**
  - Atenção: hoje `BOTH = frozenset(TextureKind)` em `builtin.py`, então só acrescentar `ENTITY` ao enum ligaria
    todas as regras gerais para entidades sem ninguém perceber. `BOTH` passa a ser `{ITEM, BLOCK}` e cada regra que
    vale para entidade declara isso: `TOO_MANY_COLORS` e `LOW_CONTRAST` sim, com limiares próprios em
    `thresholds.py`; `ORPHANS` **não** (atlas vanilla tem muitos pixels isolados por design: olhos, detalhes, bordas
    de face).
  - Limiar de cores para entidade: aviso acima de 96 cores distintas (o vanilla fica bem abaixo; acima disso é sinal
    de recolor ruim). Valor a calibrar com 3 mobs reais (CA9).
  - Métricas no report de entidade: `color_count`, `contrast`, `coverage` (fração de pixels com alfa > 0) e o tamanho
    `width`/`height`. Regras de item (silhueta, fragmentação) e de bloco (seamless) não rodam.
- **Prévia** (`core/preview/sheet.py`, `entity_sheet`)
  - Atlas inteiro ampliado (fator inteiro para ~512 px de largura: 64 → ×8, 128 → ×4, 256 → ×2) sobre xadrez.
  - **Grade a cada 8 px da textura** com números de coluna e linha nas bordas (fonte da SPEC-009), para o Claude
    ler coordenadas de `area` e de `patch_texture`.
  - Paleta: as 24 cores mais usadas, em ordem de uso.
  - Linha final antes/depois (`comparison_row` da SPEC-016) com `VANILLA` e `NEW`.
  - Sem 3D nesta fase.
- **Serviço**: `generate`, `patch` e `validate` funcionam com `kind='entity'` (o `patch` refaz report e prévia com a
  folha de entidade e recarrega o vanilla para o antes/depois, como na SPEC-016). `convert` com `entity` → erro.
- **MCP**
  - `kind` das tools (`list_vanilla_textures`, `validate_texture`) aceita `entity`; `convert_image` recusa `entity`
    com mensagem que aponta para o modo vanilla.
  - `instructions`: variante de mob → `entity/<mob>/<mob>` com `recolor` em regras por cor (`source` = cor de
    `get_vanilla_texture`) e, se preciso, `area`; ovo de spawn → `item/<mob>_spawn_egg`. Dizer que mob do zero e
    geometria ainda não existem.

## Fora de escopo
- Geometria, moldes de modelo, máscara de regiões nomeadas ("cabeça", "braço"), luz por face, prévia 3D (fase 2).
- Modo `describe`/`reference` para entidades, export para `assets/<modid>/textures/entity/` e código do modelo
  (fase 3 / SPEC-010).
- Camadas extras (olhos que brilham, segunda camada de roupa) como saídas separadas: cada camada é uma spec própria
  por enquanto (ex.: `entity/spider/spider_eyes`).
- Armaduras (`entity/equipment/...`) com prévia num boneco.

## Decisões (aprovadas pelo dev em 2026-12-20)
- **D1 — tamanho de entidade.** Aprovado: ignorar `size` e manter o tamanho do vanilla. Descartado por ora: novo campo
  `size: Literal[16, 32, 64] | None` com `None` = "tamanho do vanilla" para todos os `kind` (mudaria o schema de
  item/bloco também; deixar para uma SPEC de limpeza).
- **D2 — `area` retangular.** Aprovado: entra já, por ser barata e destravar recolor por parte sem esperar a fase 2.
- **D3 — candidatos com alfa > 0.** Aprovado: vale para todos os `kind` (itens e blocos vanilla têm alfa binário, o
  resultado deles não muda; os goldens da SPEC-016 têm de continuar iguais byte a byte, CA10).

## Critérios de aceite
- [x] CA1 Com um `.jar` sintético que tem `entity/test_mob/test_mob.png` (64×32, pele verde, camisa ciano, 1 pixel
  semitransparente), `generate` com `kind='entity'`, `mode='vanilla'` grava textura 64×32, prévia, report e
  `.spec.json`; rodar o `.spec.json` de novo reproduz o PNG byte a byte.
- [x] CA2 `kind='entity'` com `describe`/`reference`, `entity/` com `kind='item'` e `block/` com `kind='entity'` →
  erro de validação com mensagem que diz o que usar.
- [x] CA3 Duas regras por cor (`source` verde → vermelho, `source` ciano → preto-azulado) recolorem cada grupo sem
  tocar no outro; alfa de todos os pixels igual ao original, inclusive o semitransparente (que também muda de cor).
- [x] CA4 `area` limita a regra ao retângulo: pixels do mesmo grupo de cor fora dele não mudam; `area` fora da
  textura → erro com o tamanho da textura.
- [x] CA5 Report de entidade traz `color_count`, `contrast`, `coverage`, `width`, `height`; não traz issues de
  silhueta, fragmentação, seamless nem órfãos; mais de 96 cores → aviso `TOO_MANY_COLORS`.
- [x] CA6 Prévia de entidade: atlas ampliado com grade a cada 8 px e números, paleta com até 24 cores e linha
  `VANILLA`/`NEW`; golden revisado visualmente.
- [x] CA7 `patch_texture` numa textura de entidade 64×32 aceita `x` até 63 e `y` até 31, recusa fora disso e refaz a
  prévia de entidade com o antes/depois.
- [x] CA8 MCP: `list_vanilla_textures(kind='entity')` lista só `entity/...`; `validate_texture(kind='entity')`
  funciona; `convert_image(kind='entity')` recusa com mensagem que aponta o modo vanilla; `instructions` falam de
  variantes de mob e ovos de spawn.
- [ ] CA9 Verificação manual com o jogo real (dev): variantes de `entity/zombie/zombie`, `entity/creeper/creeper` e
  `entity/spider/spider` parecem vanilla na prévia e no jogo; limiar de cores calibrado.
- [x] CA10 Goldens e testes da SPEC-016 continuam passando sem mudança (item e bloco inalterados).

## Testes
Unit: domínio (validações de `kind`/prefixo/`area`), recolor com `area` e alfa parcial (arrays), regras de validação
por `kind`, `entity_sheet` (tamanho e grade). Integração: serviço e MCP com o `.jar` sintético de
`tests/helpers/vanilla.py` (acrescentar a entidade de teste). Nenhuma textura da Mojang no repositório.

## Notas
- 2026-12-20: SPEC escrita a partir da análise de mobs (o que a ferramenta já tem e o que falta). Fases 2 e 3
  registradas no Contexto; cada uma vira uma SPEC própria quando a fase 1 estiver pronta.
- 2026-12-20: dev aprovou D1, D2 e D3 como propostas. SPEC pronta para implementar.
- 2026-12-20, implementação:
  - `TextureKind.ENTITY`; `Metrics.width`/`height` (só entidades); `RecolorSpec.area` (alias simples
    `Area`, para ficar dentro do schema sem `$defs` sem descrição); `ENTITY_PREFIX` em `domain/vanilla.py`.
  - Além do previsto: `_DEFAULT_METHOD` (downscale) e `DEFAULT_EXTRACT_COLORS` ganharam `ENTITY` (davam
    `KeyError` no `resolve_spec`); `resolve_spec` só põe `tiling='seamless'` em blocos.
  - `measure` separa os três `kind` com `match`; entidade não mede órfãos, componentes nem simetria.
  - `color_counts` (catálogo) também passou a contar pixels com alfa > 0 (coerente com D3).
  - Prévia: `atlas_grid_overlay` (grade a cada 8 px), `top_color_entries`/`top_color_swatches` (24 mais
    usadas + "+N"), `entity_panels`/`entity_sheet`; golden `preview/entity_sheet` revisado.
  - Teste rápido com o jogo real (26.4.1): `entity/zombie/zombie` (64x64, 37 cores) recolorido com
    `source='auto'` muda só a pele; report sem issues. CA9 (zumbi, creeper e aranha no jogo) fica com o dev.
