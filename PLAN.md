# PLAN — texture-gen

> Gerador de texturas no estilo Minecraft (Java Edition), pensado para ser **operado pelo Claude**.
> O Claude **desenha** a textura numa especificação estruturada (uma grade de texto, 1 caractere = 1 pixel),
> **recolore** uma textura do jogo ou **adapta uma imagem**, e a ferramenta faz a parte técnica e
> determinística. Depois o Claude **olha a prévia** e corrige.

Documento de arquitetura e roadmap. O desenvolvimento é dividido em **SPECs** em [`specs/`](specs/README.md):
uma SPEC por unidade entregável, implementada e revisada isoladamente no Claude Code.

---

## 1. Visão geral

### 1.1 Problema
- Imagens de IA têm cerca de 1024×1024 pixels. Uma textura do Minecraft tem **16×16** (256 pixels).
  A redução ingênua gera borrão, cores demais e silhueta perdida.
- O Claude desenha bem pixel por pixel quando escreve a textura como uma **grade de texto**, vê o resultado e corrige. Às
  cegas, por coordenadas ou só com parâmetros, não (ver SPEC-022).
- As texturas precisam seguir convenções: paleta curta em *ramps*, luz vindo do canto superior esquerdo, contorno em itens, blocos que emendam (tiling) e arquivos JSON do mod.

### 1.2 Solução
Uma biblioteca Python determinística, exposta por três interfaces:

| Interface | Quem usa | Para quê |
|---|---|---|
| **MCP server** (stdio) | Claude Desktop (aba Chat), Claude Code | Requisito principal: chamar a ferramenta pelo Claude Chat. As tools retornam a **prévia como imagem**, que o Claude vê. |
| **CLI** (`texgen`) | Claude Code (via skill), humanos, CI | Uso em terminal e scripts. |
| **Skill** (`skill/SKILL.md`) | Claude Code / claude.ai | Ensina ao Claude o fluxo, as regras de estilo e o formato da spec. |

### 1.3 Modos de geração

| Modo | Para quê | Como |
|---|---|---|
| `compose` | Coisas novas (item, bloco, mob) | O Claude **desenha**: camadas em grade de texto (1 caractere = 1 pixel, cores exatas), com formas e materiais vanilla como apoio. Uma imagem pode servir de guia. |
| `vanilla` | Variantes do que já existe | Recolore uma textura do Minecraft instalado. |
| `reference` | Converter uma imagem pronta | Pré-processo → downscale → quantização. |

```
 descrição, imagem ──► Claude escreve a TextureSpec ──► pipeline do modo ──► pós-processo ──► edições
                              ▲                                                                  │
                              │                                                                  ▼
                              └── Claude olha a prévia + o report e corrige ◄── prévia ◄── validação
```

Os geradores procedurais (modo `describe`) foram retirados na [SPEC-022](specs/SPEC-022-free-drawing.md): eles
decidiam o desenho no lugar do Claude.

O **ciclo de revisão** (gerar → ver a prévia → corrigir) é parte do produto, não um detalhe.

### 1.4 Requisitos

**Funcionais**
- RF01. Gerar textura de **item** e de **bloco** em **16×16** (obrigatório). 32×32 e 64×64 são opcionais, pelo mesmo caminho de código.
- RF02. Desenho livre (`compose`): gerar a partir de `TextureSpec` sem nenhuma imagem de entrada.
- RF03. Modo referência: converter uma imagem (PNG/JPG/WebP) em textura.
- RF04. Blocos com faces distintas (`top`, `side`, `bottom`, `front`) e textura que emenda (*seamless*).
- RF05. Gerar prévias ampliadas: textura ×16, tiling 3×3, cubo isométrico e item em slot de inventário.
- RF06. Exportar para a estrutura do mod: `assets/<modid>/textures/{item,block}/`, modelos JSON, blockstate e `lang`.
- RF07. Relatório de validação legível por máquina (JSON) e por humano.
- RF08. Patch de pixels: o Claude corrige pixels específicos de uma textura existente.
- RF09. Ser chamável pelo Claude Chat (MCP) e pelo Claude Code (skill + CLI).

**Não funcionais**
- RNF01. **Determinismo**: mesma spec + mesma seed = mesmo PNG, byte a byte.
- RNF02. Núcleo puro: sem I/O nem estado global em `core/`. Testável com arrays NumPy.
- RNF03. Dependências leves: núcleo com Pillow, NumPy e SciPy. Nada de PyTorch ou ONNX no núcleo.
- RNF04. Rapidez: uma textura 16×16 com prévia em menos de 1 s numa máquina comum.
- RNF05. Tipagem estrita (`mypy --strict`) e cobertura de pelo menos 85% em `core/` e `pipeline/`.
- RNF06. Saída sempre em PNG RGBA de 8 bits, sem antialiasing e sem metadados desnecessários.

### 1.5 Fora de escopo (v1)
- Gerar imagens com IA dentro da ferramenta (a referência vem de fora).
- Skins e armaduras (fase futura, ver §9). Mobs entraram pelas SPECs 017, 020 e 021.
- Interface gráfica.
- Minecraft Bedrock.

---

## 2. Stack e versões

Versões consultadas no PyPI em **2026-12-06**. O Context7 não estava disponível na sessão de planejamento:
**na SPEC-000, peça ao Claude Code para confirmar as versões e APIs com o Context7** antes de travar o `uv.lock`.

| Item | Versão | Uso |
|---|---|---|
| Python | **3.15** (3.15.2) | Runtime. Pillow, NumPy, SciPy e pydantic-core já publicam wheels cp315 para Windows. |
| uv | mais recente | Instalação, venv, lock e scripts |
| Pillow | 13.0.0 | I/O de imagem, redimensionamento das prévias |
| NumPy | 2.5.5 | Representação interna (arrays RGBA) |
| SciPy | 1.18.1 | `ndimage`: componentes conectados, rótulos, morfologia |
| Pydantic | 2.14.x | Modelos de domínio, validação da `TextureSpec`, JSON Schema |
| Typer | 0.29.x | CLI |
| mcp (SDK oficial) | 2.3.x | MCP server. **Confirmar a API da v2 no Context7.** |
| pytest / pytest-cov | 9.2 / 7.1 | Testes |
| Hypothesis | 6.170.x | Testes de propriedade (ex.: "nunca mais de N cores") |
| Ruff | 0.17.x | Lint + format |
| mypy | 2.4.x | Tipagem estrita |
| pre-commit | 4.7.x | Hooks |
| MkDocs + Material + mkdocstrings-python | 1.6.1 / 9.8.2 / 2.0.x | Documentação |

**Opcional (extra `bg`)**: `rembg` (remoção de fundo por IA). Ele depende do `onnxruntime`, que **ainda não tem wheel para
Python 3.15**. Por isso fica como *extra* opcional, e o núcleo tem um removedor de fundo próprio (flood-fill por cor de borda),
suficiente para imagens geradas com fundo liso. Peça "fundo branco liso" no prompt da IA geradora.

> Observação: a equipe do Material for MkDocs lançou o **Zensical** como sucessor. MkDocs + Material continuam
> funcionando. Vale reavaliar na SPEC-015 se faz sentido migrar.

---

## 3. Arquitetura

### 3.1 Camadas

Arquitetura em camadas, no estilo **ports & adapters (hexagonal)**:

```
┌───────────────────────────── adapters (entrada) ─────────────────────────────┐
│   cli/ (Typer)              mcp/ (MCP server)              skill/ (SKILL.md)   │
└───────────────────────────────────┬─────────────────────────────────────────┘
                                    │ chamam apenas ▼
┌──────────────────────────── application/ ───────────────────────────────────┐
│  TextureService (Facade): generate(), convert(), patch(), validate(),          │
│  preview(), export()  →  monta e executa o Pipeline, devolve TextureResult    │
└───────────────────────────────────┬─────────────────────────────────────────┘
                                    ▼
┌──────────────────────────── pipeline/ ──────────────────────────────────────┐
│  Pipeline (Chain of stages) · Stage Protocol · PipelineContext · builders     │
└───────────────────────────────────┬─────────────────────────────────────────┘
                                    ▼
┌──────────────────────────── core/ (puro, sem I/O) ──────────────────────────┐
│  color/  compose/  entity/  downscale/  postprocess/  validation/  preview/  noise │
└───────────────────────────────────┬─────────────────────────────────────────┘
                                    ▼
┌──────────────────────────── domain/ ────────────────────────────────────────┐
│  TextureSpec, Palette, Color, Ramp, TextureKind, Face, Report… (Pydantic)      │
└─────────────────────────────────────────────────────────────────────────────┘
          infra/ (adapters de saída): image_io, filesystem export, config, logging
```

**Regra de dependência**: as setas só apontam para baixo. `core/` não importa `pipeline/`, `application/` nem
adapters. `domain/` não importa nada do projeto. Isso é verificado num teste de arquitetura (SPEC-000)
que inspeciona os imports.

### 3.2 Representação interna
- Imagem = `numpy.ndarray` `uint8`, shape `(H, W, 4)` (RGBA). Alias de tipo: `RGBAImage`.
- A matemática de cor (distância, ramps, quantização) é feita em **OKLab** (`float32`), perceptualmente uniforme.
- Toda aleatoriedade usa `numpy.random.Generator` criado a partir da `seed` da spec. Nunca `random` global.

### 3.3 Design patterns (e por quê)

| Pattern | Onde | Motivo |
|---|---|---|
| **Facade** | `application.TextureService` | CLI e MCP chamam uma API única. Nenhuma regra de negócio nos adapters. |
| **Pipeline / Chain of Responsibility** | `pipeline/` | Cada etapa (`Stage`) recebe e devolve um `PipelineContext`. Fácil de inserir, remover e testar etapas. |
| **Strategy** | downscale, quantização, remoção de fundo | Vários algoritmos intercambiáveis, escolhidos pela spec (`downscale.method = "mode"`). |
| **Registry (plugin)** | `downscale/`, `validation/`, remoção de fundo | Um decorator adiciona um algoritmo ou regra sem mexer no código existente (Open/Closed). |
| **Value Object** | `Color`, `Palette`, `Ramp` | Imutáveis (`frozen=True`), comparáveis por valor, seguros para cache. |
| **Builder** | `pipeline/builders.py` | Monta o pipeline certo a partir da spec (`compose`, `vanilla` ou `reference`). |
| **Specification / Rule** | `validation/` | Cada regra de validação é um objeto `Rule` com `check(img, spec) -> list[Issue]`. Regras plugáveis. |
| **Template Method** (leve) | `Exporter` base | Fluxo de exportação comum, com etapas específicas para item e bloco. |

Evite patterns sem necessidade: nada de factory abstrata, DI container ou herança profunda.
Funções puras são o padrão em `core/`. Classes entram só onde há estado ou polimorfismo real.

### 3.4 Contrato central: `TextureSpec`

A **spec é a linguagem entre o Claude e a ferramenta**. O Claude escreve uma spec, e a ferramenta valida e executa.
O JSON Schema é gerado do modelo Pydantic e exposto pela CLI (`texgen schema`) e pelo MCP, para o Claude
sempre escrever specs válidas.

Exemplo (desenho em grade, item):

```json
{
  "name": "ruby", "kind": "item", "mode": "compose",
  "compose": {
    "legend": {"k": "#4a0f1c", "d": "#8a1c30", "b": "#b3283a", "l": "#e0586a", "w": "#ffc4c4"},
    "layers": [{"shape": {"type": "grid", "x": 4, "y": 4, "rows": [
      "..kkkk..", ".klwlbk.", "klwlbbdk", "kllbbbdk", "klbbbddk", "kbbbdddk", ".kbdddk.", "..kkkk.."
    ]}}]
  }
}
```

Exemplo (modo referência, item):

```json
{
  "name": "ember_sword",
  "kind": "item",
  "size": 16,
  "mode": "reference",
  "reference": { "path": "refs/ember_sword.png", "background": "auto", "crop": "auto" },
  "downscale": { "method": "mode", "preserve_edges": true },
  "palette": { "extract": true, "max_colors": 6, "ramp_hue_shift": 0.08 },
  "post": { "outline": "darken_base", "remove_orphans": true, "light_direction": "top_left" }
}
```

### 3.5 Resultado: `TextureResult` + `Report`
Toda operação devolve:
- caminhos dos PNGs gerados (textura e prévias)
- `Report`: métricas (nº de cores, contraste, pixels órfãos, score de tiling, simetria), `issues`
  (`severity`, `code`, `message`, `hint`) e a spec final resolvida, com os defaults aplicados.

Os `hint`s são escritos **para o Claude**. Exemplo: `"Silhueta perdeu 3 px na ponta; tente downscale.method='edge_aware'"`.

---

## 4. Organização de pastas

```
texture-gen/
├── PLAN.md                     # este documento
├── README.md                   # instalação e uso
├── CLAUDE.md                   # regras para o Claude Code neste repo
├── pyproject.toml              # projeto, deps, scripts, config de ruff/mypy/pytest
├── uv.lock
├── .python-version             # 3.15
├── .pre-commit-config.yaml
├── .gitignore
├── mkdocs.yml
├── specs/                      # SPECs de desenvolvimento (fonte da verdade do escopo)
│   ├── README.md               # índice, status e template
│   └── SPEC-0XX-*.md
├── src/
│   └── texture_gen/
│       ├── __init__.py         # __version__, API pública mínima
│       ├── py.typed
│       ├── domain/             # modelos Pydantic, enums, tipos (sem lógica de imagem)
│       │   ├── spec.py         # TextureSpec e sub-modelos
│       │   ├── color.py        # Color, Ramp, Palette (value objects)
│       │   ├── report.py       # Report, Issue, Metrics
│       │   └── types.py        # RGBAImage, Face, TextureKind…
│       ├── core/               # algoritmos puros (ndarray in → ndarray out)
│       │   ├── color/          # conversões OKLab, ramps, quantização, presets de paleta
│       │   ├── preprocess/     # remoção de fundo, recorte, normalização
│       │   ├── downscale/      # strategies: nearest, box, mode, edge_aware
│       │   ├── compose/        # grade, formas, legenda e materiais → textura
│       │   ├── noise.py        # ruído periódico dos materiais `noise`
│       │   ├── postprocess/    # outline, shading, orphans, seamless, clamp de paleta
│       │   ├── validation/     # Rule + regras
│       │   ├── preview/        # upscale, tile 3x3, cubo isométrico, slot
│       │   └── patch.py        # aplicação de patch de pixels
│       ├── pipeline/           # Stage, PipelineContext, Pipeline, builders
│       ├── application/        # TextureService (facade) e o guia de desenho (Markdown)
│       ├── infra/              # image_io, exporter (assets/JSON), settings, logging
│       └── adapters/
│           ├── cli/            # Typer app → `texgen`
│           └── mcp/            # MCP server → `texgen-mcp`
├── skill/
│   ├── SKILL.md                # instruções para o Claude
│   └── reference/              # guia de estilo, exemplos de spec, schema
├── tests/
│   ├── unit/                   # espelha src/ (core, domain…)
│   ├── integration/            # pipeline ponta a ponta, CLI, MCP
│   ├── golden/                 # PNGs esperados + specs (snapshot tests)
│   ├── fixtures/               # imagens de referência pequenas
│   └── test_architecture.py    # garante a regra de dependência entre camadas
├── examples/                   # specs prontas + imagens de exemplo
└── docs/                       # MkDocs
    ├── index.md
    ├── getting-started.md
    ├── concepts/               # spec, modos, pipeline, estilo Minecraft
    ├── guides/                 # usar com Claude Desktop, Claude Code, CLI
    ├── reference/              # API (mkdocstrings), schema, CLI, tools MCP
    └── adr/                    # Architecture Decision Records
```

Layout `src/` (evita imports acidentais do diretório de trabalho). Um pacote por camada.

---

## 5. Boas práticas de código

### 5.1 Estilo e qualidade
- **Ruff** (lint + format), linha de 100 colunas. Regras: `E, F, I, B, UP, SIM, N, RUF, PTH, NPY, PL` (ajustar na SPEC-000).
- **mypy --strict** em `src/`. Use `numpy.typing.NDArray[np.uint8]` e aliases de `domain/types.py`.
- Docstrings no **estilo Google** nas APIs públicas (o mkdocstrings lê).
- Nomes em **inglês** no código. Documentação e SPECs em **português**.
- Funções pequenas e puras. Sem estado global. Sem `print` (use `logging`, e a CLI usa `rich`/`typer.echo`).
- `pathlib.Path` sempre, nunca strings de caminho.
- Erros: exceções próprias em `texture_gen.errors` (`SpecError`, `ReferenceImageError`, `ExportError`), com
  mensagens acionáveis. Os adapters as convertem em mensagem de CLI ou erro MCP.

### 5.2 Testes
- **TDD por SPEC**: cada SPEC lista critérios de aceite que viram testes antes da implementação.
- **Unit** para `core/` com arrays sintéticos pequenos.
- **Propriedade (Hypothesis)**: invariantes como "nº de cores ≤ `max_colors`", "saída sempre `size×size`" e
  "seamless ⇒ borda esquerda compatível com a direita".
- **Golden/snapshot**: spec + seed → PNG esperado em `tests/golden/`. Atualização explícita com `--update-golden`.
- **Determinismo**: rodar duas vezes e comparar os bytes.
- **Arquitetura**: `test_architecture.py` falha se `core/` importar camadas de cima.
- Cobertura ≥ 85% em `core/` e `pipeline/`.

### 5.3 Git e fluxo
- Commits no padrão **Conventional Commits** (`feat(core): add mode downscaler`), com referência à SPEC no corpo.
- Uma branch por SPEC: `spec/022-free-drawing`.
- **pre-commit**: ruff, ruff-format, mypy, checagem de fim de linha e de arquivo grande.
- Decisões relevantes viram **ADR** em `docs/adr/` (ex.: "ADR-001: OKLab para quantização").

### 5.4 Comandos padrão (via uv)
```powershell
uv sync --all-groups          # instala tudo
uv run pytest                 # testes
uv run ruff check . ; uv run ruff format .
uv run mypy src
uv run mkdocs serve           # docs locais
uv run texgen --help          # CLI
uv run texgen-mcp             # MCP server (stdio)
```

---

## 6. Integração com o Claude

### 6.1 Claude Desktop (Chat): MCP local
O Claude Desktop inicia o servidor via stdio. Configuração em `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "texture-gen": {
      "command": "uv",
      "args": ["run", "--directory", "C:/caminho/para/texture-gen", "texgen-mcp"]
    }
  }
}
```

Tools planejadas (SPEC-013):

| Tool | Entrada | Saída |
|---|---|---|
| `get_spec_schema` | — | JSON Schema da `TextureSpec` |
| `get_drawing_guide` | — | guia de arte e exemplos completos de desenho em grade |
| `list_palettes` | — | presets de paleta |
| `generate_texture` | `TextureSpec` | Report + **imagens da prévia** (ImageContent) |
| `patch_texture` | caminho + lista de pixels `{x,y,color}` | Report + prévia |
| `validate_texture` | caminho + kind | Report |
| `export_texture` | caminho(s) + modid + raiz | arquivos escritos |

A imagem de referência chega como **caminho local** (o usuário salva a imagem gerada pela outra IA numa pasta).
Opcional: aceitar base64 no futuro.

> Para o claude.ai na web seria preciso um MCP remoto (HTTP), que está fora do escopo da v1.
> A arquitetura já permite, porque o transporte fica só no adapter.

### 6.2 Claude Code: skill + CLI (ou o mesmo MCP)
`skill/SKILL.md` ensina:
1. Escolher o modo (`compose`, `vanilla` ou `reference`) e o kind (item, bloco ou mob).
2. Ler o guia de desenho e consultar `texgen schema`.
3. Escrever a spec, rodar `texgen generate spec.json --preview`.
4. **Abrir a prévia** (`*_preview.png`) e avaliar com um checklist de estilo.
5. Iterar: ajustar a spec ou aplicar `texgen patch`. Repetir enquanto houver algo a corrigir e mostrar ao usuário.
6. Exportar para o mod.

Também traz o **guia de estilo Minecraft** (em `skill/reference/style-guide.md`):
luz no canto superior esquerdo, 3 a 5 tons por material, *hue shift* nas sombras, contorno de item mais escuro que o tom
base (nunca preto puro), sem pixels órfãos e silhueta legível em 16×16.

---

## 7. Roadmap em SPECs

Detalhes em [`specs/README.md`](specs/README.md). Ordem recomendada (dependências respeitadas):

| Fase | SPEC | Entrega |
|---|---|---|
| 0. Fundação | **SPEC-000** Bootstrap do projeto | uv, pyproject, ruff, mypy, pytest, pre-commit, layout, teste de arquitetura |
| 1. Núcleo | **SPEC-001** Modelos de domínio | `TextureSpec`, `Palette`, `Report`, JSON Schema |
|  | **SPEC-002** Cor e paletas | OKLab, ramps com hue shift, quantização, presets vanilla |
|  | **SPEC-003** I/O e pré-processamento | carregar referência, remover fundo, recortar |
| 2. Modo referência | **SPEC-004** Downscale | strategies `nearest`, `box`, `mode`, `edge_aware` |
|  | **SPEC-007** Pós-processamento | outline, shading, órfãos, seamless, clamp |
|  | **SPEC-008** Validação | regras + métricas + hints |
|  | **SPEC-009** Prévias | ×16, 3×3, cubo isométrico, slot |
| 3. Criação | **SPEC-016** e **017** Base vanilla | recolorir blocos, itens e mobs do jogo |
|  | **SPEC-018** a **021** `compose` | camadas, materiais, imagem como guia e mobs |
|  | **SPEC-022** Desenho livre | grade de texto, faces de bloco e guia de desenho (substitui as SPECs 005 e 006) |
| 4. Orquestração | **SPEC-010** Export Minecraft | PNG + modelos + blockstate + lang (+ mcmeta) |
|  | **SPEC-011** Pipeline e TextureService | stages, builders, facade, patch |
| 5. Interfaces | **SPEC-012** CLI | `texgen` |
|  | **SPEC-013** MCP server | `texgen-mcp` + config do Claude Desktop |
|  | **SPEC-014** Skill | `SKILL.md` + guia de estilo + exemplos |
| 6. Docs | **SPEC-015** Documentação | MkDocs + mkdocstrings + guias |

**MVP** = SPECs 000 a 004, 007 a 009, 011 e 013, com geração de item por referência e de bloco,
em 16×16, pelo Claude Desktop. As demais SPECs completam a v1.

---

## 8. Como desenvolver com o Claude Code

1. Abra a pasta `texture-gen` no Claude Code. O `CLAUDE.md` será lido automaticamente.
2. Para cada SPEC, na ordem da tabela:
   ```
   Implemente a specs/SPEC-00X-*.md. Siga o CLAUDE.md. Escreva primeiro os testes dos critérios
   de aceite, depois a implementação. Ao final, rode pytest, ruff e mypy e atualize o status da SPEC.
   ```
3. Revise o diff, rode os testes e faça o commit. Marque a SPEC como `Done` em `specs/README.md`.
4. Se uma decisão mudar o desenho, atualize a SPEC **antes** do código (a SPEC é a fonte da verdade) e registre um ADR, se relevante.

---

## 9. Evolução futura (pós-v1)
- **Animação**: tiras de quadros + `.png.mcmeta` (lava, portal, itens brilhando).
- **Conjuntos por material**: um comando gera espada, picareta, machado, pá, enxada, armadura e bloco com a mesma paleta.
- **Armadura**: layout `layer_1`/`layer_2` + prévia num boneco.
- **Entidades/modelos**: atlas UV a partir de `.bbmodel` (Blockbench).
- **Extração de faces em perspectiva**: referência mostrando um cubo 3D → faces planas (homografia).
- **MCP remoto** (HTTP) para uso no claude.ai web.
- **Integração com o SpriteForge**: extrair `color/` e `preview/` para um pacote compartilhado, se houver duplicação real.

## 10. Riscos

| Risco | Mitigação |
|---|---|
| Downscale de imagem de IA perder a silhueta | Strategies múltiplas, `edge_aware`, validação de silhueta com hint e ciclo de revisão pela prévia |
| Fundo complexo na referência | Pedir fundo liso no prompt da IA geradora; extra `rembg` quando houver wheel cp315 |
| API do SDK MCP v2 diferente do esperado | Confirmar no Context7 na SPEC-013; o adapter é fino e isolado |
| Desenho do Claude fraco ou "genérico" | Guia de desenho com exemplos, texturas vanilla parecidas como estudo e ciclo de revisão pela prévia |
| Escopo crescer (mobs, animação) | Fora da v1, listado no §9 |
