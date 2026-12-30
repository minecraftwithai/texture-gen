# texture-gen

Gerador de texturas no estilo **Minecraft (Java Edition)**, feito para ser operado pelo **Claude**.

- **Desenho livre (`compose`):** você descreve ("espada de obsidiana com cabo dourado") ou manda uma imagem, e o Claude desenha pixel a pixel numa grade de texto. Vale para itens, blocos (com faces diferentes) e mobs.
- **Itens 3D na mão:** modelo próprio, ou uma parte de um mob, com o desenho plano no inventário, como a luneta do jogo.
- **Animação e transparência:** lava, fogo, brilho, vidro e fantasmas.
- **Base vanilla (`vanilla`):** variantes de texturas do seu Minecraft, trocando as cores.
- **Conversão (`reference`):** uma imagem pronta vira textura 16×16 com paleta, contorno e luz no estilo do jogo.
- **Ciclo de revisão:** toda geração produz uma folha de prévia (ampliada, repetida 3×3, cubo isométrico, slot de inventário) que o Claude analisa para ajustar o resultado.
- **Pronto para o mod:** exporta PNG + modelos JSON + blockstate + `lang` na estrutura `assets/<modid>/`.

> Status: em desenvolvimento. Veja o [PLAN.md](PLAN.md) e as [SPECs](specs/README.md).

---

## Requisitos

| Ferramenta | Versão |
|---|---|
| WSL 2 + Ubuntu | no Windows (ver abaixo) |
| [uv](https://docs.astral.sh/uv/) | mais recente |
| Python | 3.15 (o uv instala automaticamente) |
| Git | qualquer versão recente |
| Claude Desktop e/ou Claude Code | para usar com o Claude |

> **Windows: use o WSL.** O Smart App Control do Windows 11 bloqueia os launchers `.exe` do `.venv`, a DLL do
> `cryptography` (usada pelo `mcp`) e o `mypy`. Por isso o projeto roda dentro do WSL 2 (Ubuntu). No macOS e no
> Linux, siga os mesmos passos direto no terminal.

## Instalação

### 0. (Windows) Instalar o WSL com Ubuntu

No PowerShell como administrador:

```bash
wsl --install -d Ubuntu
```

Reinicie, abra o **Ubuntu** pelo menu Iniciar e crie o usuário. Todos os comandos a seguir rodam no terminal do Ubuntu.

### 1. Instalar o uv

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

```bash
source ~/.local/bin/env
```

```bash
uv --version
```

### 2. Clonar e instalar o projeto

Clone **dentro do sistema de arquivos do Linux** (`~`), não em `/mnt/c/...`: o acesso aos discos do Windows pelo WSL é bem
mais lento.

```bash
mkdir -p ~/projects && cd ~/projects
```

```bash
git clone <url-do-repositorio> texture-gen
```

```bash
cd texture-gen
```

```bash
uv sync
```

O `uv sync` baixa o Python 3.15 (definido em `.python-version`), cria o `.venv` e instala as dependências travadas no `uv.lock`.

Para desenvolvimento (testes, lint, docs):

```bash
uv sync --all-groups
```

```bash
uv run pre-commit install
```

Dica: o VS Code abre a pasta do WSL com `code .` (extensão *WSL*), e o Explorer do Windows a acessa em
`\\wsl.localhost\Ubuntu\home\<usuario>\projects\texture-gen`.

### 3. Testar a instalação

```bash
uv run texgen --version
```

A geração de texturas é feita pelo servidor MCP (abaixo); os comandos da CLI chegam com a SPEC-012.

### Extra opcional: remoção de fundo com IA

```bash
uv sync --extra bg
```

> O `rembg` depende do `onnxruntime`, que ainda não publica wheels para Python 3.15. Sem esse extra, a ferramenta usa um
> removedor de fundo próprio, que funciona bem com imagens de **fundo liso**.

---

## Uso com o Claude

### Claude Desktop (Chat), via MCP

1. Abra o arquivo de configuração do Claude Desktop:
   - Windows: `%APPDATA%\Claude\claude_desktop_config.json`
   - macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`
2. Adicione o servidor.

   **Windows (projeto no WSL):** o Claude Desktop chama o `wsl.exe`, que roda o servidor dentro do Ubuntu via stdio.
   Troque `<usuario>` pelo seu usuário do Ubuntu (`whoami`):

```json
{
  "mcpServers": {
    "texture-gen": {
      "command": "wsl.exe",
      "args": [
        "-d", "Ubuntu",
        "-e", "/usr/bin/env",
        "TEXGEN_WORKDIR=/home/<usuario>/texgen-out",
        "TEXGEN_ALLOWED_DIRS=/home/<usuario>:/mnt/c/Users/<usuario-windows>/Pictures",
        "/home/<usuario>/.local/bin/uv", "run",
        "--directory", "/home/<usuario>/projects/texture-gen",
        "texgen-mcp"
      ]
    }
  }
}
```

   - Os caminhos são absolutos porque o `wsl.exe -e` não carrega o `PATH` do shell (onde o `uv` foi instalado).
   - Variáveis do bloco `env` do Claude Desktop não chegam ao Linux; por isso elas vão em `/usr/bin/env`.
     Para gravar a saída no Windows, use um caminho `/mnt/c/...` (por exemplo, a pasta `resources` do mod).
   - O servidor só lê arquivos do `TEXGEN_WORKDIR` e das pastas de `TEXGEN_ALLOWED_DIRS` (separadas por `:`; o padrão é
     a home do Ubuntu). Para usar imagens de referência salvas no Windows, inclua a pasta delas em `/mnt/c/...`.
     Caminhos relativos nas tools partem do `TEXGEN_WORKDIR`.

   **macOS / Linux:**

```json
{
  "mcpServers": {
    "texture-gen": {
      "command": "uv",
      "args": ["run", "--directory", "/caminho/para/texture-gen", "texgen-mcp"],
      "env": {
        "TEXGEN_WORKDIR": "/caminho/para/saida",
        "TEXGEN_ALLOWED_DIRS": "/caminho/para/referencias"
      }
    }
  }
}
```

3. Reinicie o Claude Desktop e peça, por exemplo:
   > "Crie a textura de um minério ciano em pedra, 16x16."

   O Claude recebe a folha de prévia como imagem na própria conversa e pode ajustar o resultado.

Tools do servidor:

| Tool | O que faz |
|---|---|
| `get_spec_schema` | JSON Schema da `TextureSpec` |
| `get_drawing_guide` | guia de desenho: regras de arte e exemplos completos em grade |
| `list_palettes` | presets de paleta |
| `generate_texture` | gera a partir de uma spec; devolve o resumo do report **e a prévia (PNG)** |
| `convert_image` | atalho: imagem de referência → textura, com paleta extraída |
| `get_chat_image` | pega a imagem que o usuário acabou de colar no Chat; sem ela, lista as imagens salvas no último dia |
| `import_pixel_art` | lê uma imagem em pixel art pixel por pixel e guarda o desenho, para editar numa camada `sprite` |
| `analyze_reference` | separa as cores de uma imagem em grupos, para usar no desenho |
| `list_models` | modelos que podem ser pintados: os do jogo e os importados |
| `import_model` | abre um modelo do Blockbench (`.bbmodel`), inteiro ou só uma parte |
| `patch_texture` | edita pixels de uma textura e refaz o report e a prévia |
| `validate_texture` | mede um PNG e lista os problemas |
| `preview_screen` | monta uma tela com as peças, ícones e textos, e mostra como fica no jogo |
| `export_texture` | escreve no mod: PNG, animação, modelos, blockstate, `items/`, nome, partículas e telas |
| `list_vanilla_textures` | busca texturas do **seu** Minecraft (`block/diamond_ore`, `item/diamond_sword`…) |
| `get_vanilla_texture` | mostra uma textura vanilla: cores (para recolorir) e prévia |
| `download_minecraft` | baixa o client oficial da Mojang para um cache local (o Claude pergunta antes) |

**Desenho livre (para o que não existe no jogo).** Cada caractere da grade é um pixel, na cor exata da legenda; `.` não
pinta. O Claude olha a prévia e corrige as linhas. Exemplo, uma gema:

```json
{"name": "ruby", "kind": "item", "mode": "compose",
 "compose": {
   "legend": {"k": "#4a0f1c", "d": "#8a1c30", "b": "#b3283a", "l": "#e0586a", "w": "#ffc4c4"},
   "layers": [{"shape": {"type": "grid", "x": 4, "y": 4, "rows": [
     "..kkkk..", ".klwlbk.", "klwlbbdk", "kllbbbdk", "klbbbddk", "kbbbdddk", ".kbdddk.", "..kkkk.."]}}]}}
```

Para lâminas, cabos e hastes, a forma `band` leva um corte escrito pelo Claude ao longo de um eixo. Com
`"compare_with": "item/netherite_sword"`, a prévia mostra o resultado ao lado da textura do jogo.

Com `"in_hand": "handheld"` (ferramentas, armas e cajados) ou `"generated"` (os demais itens), a prévia mostra também o
item na mão, em 1ª pessoa e na visão dos outros jogadores. O jogo usa a mesma textura nos dois casos.
Para um cajado ou uma lança, `in_hand` aceita também uma pose própria (`rotation`, `translation` e `scale`), com os mesmos
números do `display` do modelo do mod.

As correções feitas com `patch_texture` ficam no `.spec.json` (campo `edits`) e voltam ao gerar de novo.

**Base vanilla (para variantes).** Quando o pedido é uma versão de algo que já existe, o Claude parte da textura do jogo
e troca só as cores (`mode: "vanilla"`). Exemplo, minério de rubi:

```json
{"name": "ruby_ore", "kind": "block", "mode": "vanilla",
 "vanilla": {"texture": "block/diamond_ore", "base": "block/stone", "recolor": [{"to": "#d01c3a"}]}}
```

As texturas vanilla são da Mojang: a ferramenta **não as distribui**, só lê o client `.jar` do Minecraft instalado na
sua máquina (`%APPDATA%\.minecraft` no Windows; mude com `TEXGEN_MINECRAFT_DIR`). Se a versão ainda não foi aberta no
launcher, `download_minecraft` baixa o client oficial para `TEXGEN_CACHE_DIR` (padrão `%LOCALAPPDATA%\texture-gen`).

**Imagem colada no Chat.** O Chat não entrega a imagem às ferramentas, mas quem cola copiou antes: `get_chat_image` a pega da
área de transferência. Só lê imagens, só quando é chamada, e nunca lê texto. No Linux precisa de `wl-clipboard` (Wayland) ou
`xclip` (X11). No WSL isso ainda não foi testado: se a imagem não for encontrada, salve-a e diga o caminho.

**Exportar para o mod.** Aprovada a textura, peça "coloca no meu mod" e diga o id e a pasta do mod. `export_texture` escreve em
`assets/<modid>/` no formato do jogo, não troca arquivos seus sem pedir e avisa o que falta fazer no código. A pasta do mod
precisa estar em `TEXGEN_ALLOWED_DIRS`.

### Claude Code, via skill

Copie (ou crie um link de) a pasta `skill/` para a pasta de skills do Claude Code. Com o Claude Code rodando no WSL:

```bash
mkdir -p ~/.claude/skills && cp -r skill ~/.claude/skills/texture-gen
```

O Claude Code passa a usar a CLI `texgen` seguindo o fluxo descrito em `skill/SKILL.md`.
Outra opção é registrar o mesmo MCP server no Claude Code.

---

## Uso pela CLI

```bash
uv run texgen generate minha_spec.json
```

```bash
uv run texgen convert refs/espada.png --kind item --name ember_sword
```

```bash
uv run texgen export out/ember_sword --modid meumod --root /mnt/c/caminho/do/mod/src/main/resources
```

```bash
uv run texgen schema
```

Referência completa: `uv run texgen --help` ou a documentação.

---

## Desenvolvimento

```bash
uv run pytest
```

```bash
uv run ruff check .
```

```bash
uv run ruff format .
```

```bash
uv run mypy src
```

```bash
uv run mkdocs serve
```

- O desenvolvimento segue **SPECs**: veja [`specs/README.md`](specs/README.md) para a ordem e o status.
- Regras para o Claude Code: [`CLAUDE.md`](CLAUDE.md).
- Arquitetura: [`PLAN.md`](PLAN.md).

## Estrutura

```
src/texture_gen/   código (domain, core, pipeline, application, infra, adapters)
skill/             skill do Claude
specs/             especificações de desenvolvimento
tests/             testes (unit, integration, golden)
docs/              documentação MkDocs
examples/          specs e imagens de exemplo
```

## Licença

[MIT](LICENSE).
