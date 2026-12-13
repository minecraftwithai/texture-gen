# SPEC-016 — Base vanilla (recolorir texturas do jogo)

- **Status:** In progress
- **Fase:** 3
- **Depende de:** SPEC-002, SPEC-009, SPEC-011, SPEC-013
- **Pacotes afetados:** `src/texture_gen/domain/` (`vanilla.py`, `Mode.VANILLA`, `TextureSpec.vanilla`),
  `src/texture_gen/infra/vanilla.py`, `src/texture_gen/core/vanilla/`, `src/texture_gen/core/preview/sheet.py`,
  `src/texture_gen/pipeline/`, `src/texture_gen/application/service.py`, `src/texture_gen/adapters/mcp/server.py`,
  `src/texture_gen/errors.py`

## Contexto
Um bloco de mod precisa parecer uma continuação do Minecraft. Os geradores procedurais (SPEC-005) só se aproximam
do vanilla: a pedra gerada não é a pedra do jogo. O jeito que os artistas de mod usam é partir da textura vanilla mais
próxima e trocar só o que muda (minério de rubi = `diamond_ore` com o minério em vermelho).

As texturas vanilla são da Mojang: **não entram no repositório nem são distribuídas**. A ferramenta lê o client `.jar`
do Minecraft do próprio usuário, na máquina dele. Os testes usam imagens e `.jar` sintéticos.

## Objetivo
Um modo `vanilla` que carrega uma textura do jogo e recolore só os pixels escolhidos, mantendo o desenho idêntico
(mesmos pixels, sombreamento e número de tons). E o Claude passa a usar a base vanilla como padrão para conteúdo de mod.

## Escopo
- **Onde está o jogo** (`infra/vanilla.py`, `VanillaLibrary`):
  - Pasta do Minecraft: `TEXGEN_MINECRAFT_DIR`, ou o padrão do sistema (Windows `%APPDATA%\.minecraft`, macOS
    `~/Library/Application Support/minecraft`, Linux `~/.minecraft`).
  - Cache: `TEXGEN_CACHE_DIR`, ou o padrão do sistema (Windows `%LOCALAPPDATA%\texture-gen`, outros
    `~/.cache/texture-gen`). Usa o mesmo layout `versions/<id>/<id>.jar` + `<id>.json` do launcher.
  - Versões disponíveis: as que têm `.jar` na pasta do jogo ou no cache. Sem versão na spec, usa a **release mais
    recente** disponível (`releaseTime` do `<id>.json`; se não houver release, a mais recente de qualquer tipo).
  - `list_textures(version, contains, kind)` e `read_texture(texture, version)`: lê
    `assets/minecraft/textures/<texture>.png` direto do `.jar`. Texturas animadas (tira vertical) → primeiro quadro.
  - `download(version)`: baixa o client `.jar` oficial para o cache. A URL e o SHA-1 vêm do `<id>.json` do launcher
    (ou do manifesto oficial `piston-meta.mojang.com`, se não houver). Só aceita hosts `*.mojang.com` em HTTPS e
    confere o SHA-1 antes de gravar. **Ação explícita**: nunca é chamada sozinha pelo pipeline.
- **Domínio** (`domain/vanilla.py`):
  - `RecolorSpec {source: Color | "auto" = "auto", to: Color}`.
  - `VanillaSpec {texture: "block/diamond_ore", version: str | None, base: "block/stone" | None,
    recolor: tuple[RecolorSpec, ...] (≥ 1)}`.
  - `Mode.VANILLA`; `TextureSpec.vanilla` obrigatório com `mode='vanilla'` e proibido nos outros modos;
    `reference`, `faces` e `shape` proibidos em `mode='vanilla'`.
  - Resultados para os adapters: `ColorCount {color, pixels}`, `VanillaTextureInfo {texture, version, size, colors,
    preview_path}`, `VanillaDownload {version, path, size}`.
- **Recolorir** (`core/vanilla/recolor.py`, puro):
  - Candidatos: com `base`, só os pixels que diferem da base (o minério sobre a pedra); sem `base`, todos os opacos.
  - Seleção por regra, em ordem; um pixel recolorido por uma regra não entra nas seguintes:
    - `source='auto'` com `base`: todos os candidatos. Sem `base`: o grupo de cor dominante (cores com croma OKLab ≥
      0.03 e matiz a até 30° do matiz mais frequente, pesado por pixels).
    - `source=<cor>`: as cores candidatas com croma ≥ 0.03 e matiz a até 30° do matiz dessa cor.
  - Transferência em OKLab sobre as cores selecionadas: soma à luminosidade a diferença entre a de `to` e a média do
    grupo; multiplica o croma pela razão entre o de `to` e o médio do grupo; gira o matiz pela diferença de matiz.
    Assim as variações do vanilla (tons, *hue shift*) são mantidas. Resultado limitado ao gamut sRGB.
  - Alfa e pixels não selecionados ficam iguais.
- **Pipeline** `vanilla+item` e `vanilla+block`: `LoadVanilla → Recolor → Validate → RenderPreview` (sem
  pós-processamento, que mudaria o desenho; sem paleta resolvida). `LoadVanilla` recebe o leitor injetado pela
  `application`. Tamanho da textura diferente de `spec.size` → `SpecError` com o tamanho certo.
- **Spec resolvida**: em `mode='vanilla'`, `post.outline` vira `none`. O serviço fixa `vanilla.version` na versão usada
  (reprodução byte a byte pelo `.spec.json`).
- **Prévia**: a folha normal (item ou bloco) ganha uma linha final **antes/depois**: `VANILLA` e `NEW` ampliados.
- **Serviço**: `TextureService(..., vanilla: VanillaLibrary | None)` (padrão lido do ambiente), `vanilla_textures`,
  `vanilla_texture` (cores com contagem + prévia gravada em `<workdir>/_vanilla/`) e `download_minecraft`.
- **MCP**: tools `list_vanilla_textures`, `get_vanilla_texture` (texto + imagem) e `download_minecraft` (a descrição
  manda pedir confirmação ao usuário antes). As `instructions` passam a dizer:
  - Conteúdo de mod: **partir da textura vanilla mais próxima** (minério → `block/<x>_ore` com `base` na pedra ou
    deepslate; ferramenta → `item/diamond_<tool>`; gema/lingote → `item/diamond`/`item/iron_ingot`) e recolorir.
  - Prompt vago: usar as imagens que a pessoa mandou e o vanilla como base.
  - Do zero (geradores procedurais, referência livre): só quando a pessoa pedir.

## Fora de escopo
- Blocos com faces diferentes a partir do vanilla (ex.: tronco `top`/`side`): uma textura por spec por enquanto.
- Recolorir com máscara desenhada à mão ou trocar formas (use `patch_texture` depois).
- CLI (SPEC-012) e instalação nativa no Windows (próxima etapa).

## Critérios de aceite
- [x] CA1 Com um `.jar` sintético, `read_texture` devolve a textura RGBA; textura animada → primeiro quadro;
  textura ou versão inexistente → erro que lista o que existe ou diz como baixar.
- [x] CA2 Sem versão, a biblioteca escolhe a release mais recente que tem `.jar` (pasta do jogo ou cache).
- [x] CA3 `download` grava o `.jar` no cache só com SHA-1 correto; SHA-1 errado ou host fora de `*.mojang.com` → erro
  e nada gravado (teste com `fetch` falso, sem rede).
- [x] CA4 Recolorir com `base`: só os pixels diferentes da base mudam; a ordem de luminosidade dos tons selecionados é
  mantida e o matiz médio fica a ≤ 10° do de `to`.
- [x] CA5 `source=<cor>` sem `base` recolore só o grupo daquela cor (ex.: lâmina sim, cabo marrom não).
- [x] CA6 `generate` em `mode='vanilla'` grava textura, prévia com antes/depois, report e `.spec.json` com a versão
  fixada; rodar o `.spec.json` de novo reproduz o PNG byte a byte.
- [x] CA7 Tools MCP `list_vanilla_textures`, `get_vanilla_texture` (texto + PNG) e `download_minecraft` respondem
  pelo cliente MCP; as `instructions` falam da base vanilla.
- [ ] CA8 Verificação manual com o jogo real (dev): minério de rubi a partir de `diamond_ore` parece vanilla.

## Testes
Unit (infra com `.jar` sintético em `tmp_path`, recolor com arrays), integração do serviço e do MCP. Nenhuma textura
da Mojang no repositório.

## Notas
- 2026-12-13: desenho aprovado pelo dev: ler do jogo do usuário (nada distribuído), download só por ação explícita com
  confirmação, recolor por transferência em OKLab mantendo o desenho, prévia antes/depois, vanilla como padrão nas
  instructions do MCP.
- 2026-12-13, implementação:
  - `errors.VanillaError` (subclasse de `ReferenceImageError`). `VanillaLibrary` recebe `fetch` injetável: os testes
    nunca usam a rede. O download não acontece se o `.jar` já está no disco.
  - `core/vanilla/recolor.py` também expõe `color_counts` (cores de uma textura, para `get_vanilla_texture`).
  - `comparison_row` em `core/preview/sheet.py` monta a linha `VANILLA`/`NEW`; o `patch` de uma textura vanilla
    recarrega o original para mantê-la na prévia.
  - Testes: `tests/helpers/vanilla.py` cria um `.minecraft` e `.jar` sintéticos (pedra cinza, minério ciano, espada
    ciano com cabo marrom, textura animada); nenhuma textura da Mojang no repositório.
