# SPEC-013 — MCP server `texgen-mcp`

- **Status:** Review (falta o teste manual no Claude Desktop: CA5 e CA6)
- **Fase:** 5
- **Depende de:** SPEC-011
- **Pacotes afetados:** `src/texture_gen/adapters/mcp/`, `src/texture_gen/application/service.py` (`convert`), `README.md`

## Contexto
Requisito principal: **chamar a ferramenta pelo Claude Chat**. No Claude Desktop isso se faz com um MCP server local (stdio).
O diferencial é devolver a **prévia como imagem** no resultado da tool, para o Claude avaliar visualmente sem passo extra.

## Objetivo
Servidor MCP com as tools do PLAN §6.1, usando o SDK oficial `mcp` (v2.x), e instruções de instalação no Claude Desktop.

## Escopo
- **Antes de implementar:** consultar o Context7 sobre a API atual do SDK Python `mcp` v2 (como declarar tools, retornar imagem + texto, rodar via stdio e escrever as instruções do servidor).
- `server.py`: cria o servidor, registra as tools, `main()` roda via stdio. Também define as **instructions** do servidor: um texto curto com o fluxo (schema → spec → generate → olhar a prévia → patch/ajuste → export) e as regras de estilo essenciais.
- Tools:
  - `get_spec_schema()` → JSON
  - `list_generators()` / `list_palettes()` → JSON
  - `generate_texture(spec: TextureSpec)` → texto (report JSON resumido + caminhos) **+ imagem da folha de prévia**.
    O parâmetro é o modelo Pydantic: o schema completo aparece na tool e o SDK recusa spec inválida citando o campo.
  - `convert_image(image_path, kind, name, size=16, max_colors=6)` → igual ao anterior (atalho). Chama
    `TextureService.convert`, que monta a spec de referência (regra de negócio fica na `application`; a CLI reusa).
  - `patch_texture(texture_path, edits)` → report + imagem
  - `validate_texture(texture_path, kind)` → report
  - `export_texture` fica para a SPEC-010 (hoje sempre falharia).
- Texto devolvido por `generate`/`convert`/`patch`: JSON compacto com `passed`, `metrics`, `issues`, `texture_paths` e
  `preview_path` (sem a spec, que já fica no `.spec.json`).
- Erros de domínio retornam como erro de tool com mensagem acionável (sem stack trace).
- Workdir configurável por variável de ambiente `TEXGEN_WORKDIR` (padrão `~/texture-gen-out`).
- **Segurança:** caminhos de leitura e escrita resolvidos e restritos a diretórios permitidos (`TEXGEN_ALLOWED_DIRS`, padrão: workdir + diretório home do usuário). Recusa path traversal.
  - `TEXGEN_ALLOWED_DIRS` é uma lista separada por `os.pathsep` (`:` no Linux).
  - Caminho relativo é resolvido a partir do `TEXGEN_WORKDIR` (o cwd do processo do Claude Desktop é imprevisível).
  - `Path.resolve()` (segue symlinks) e o resultado precisa estar dentro de um diretório permitido.
  - Valem para `reference.path` da spec, `image_path` e `texture_path`. A escrita é sempre no workdir (`name` é
    snake_case, não sai dele).

## Fora de escopo
- Transporte HTTP/remoto (pós-v1).
- `export_texture` (entra com a SPEC-010).

## Critérios de aceite
- [x] CA1 `uv run texgen-mcp` inicia e responde a `list_tools` (teste com o cliente em memória do SDK e um via subprocess stdio).
- [x] CA2 `generate_texture` retorna conteúdo de texto **e** de imagem PNG.
- [x] CA3 Spec inválida ⇒ erro de tool com o campo problemático na mensagem.
- [x] CA4 Caminho fora dos diretórios permitidos ⇒ recusado.
- [ ] CA5 O README tem o trecho de `claude_desktop_config.json` testado manualmente no Claude Desktop (checklist no PR).
- [ ] CA6 Teste manual de ponta a ponta: no Claude Desktop, pedir "um minério ciano em pedra, 16x16" e receber a prévia na conversa.

## Testes
Integração com o cliente MCP + checklist manual.

## Notas
- 2026-12-13: lacunas resolvidas antes da implementação (aprovado pelo dev):
  - API do `mcp` 2.3 confirmada no Context7: `MCPServer(name, instructions=...)` (keyword), `ToolError` vira resultado
    com `is_error=True` e a mensagem (outras exceções só dizem "Error executing tool X"), parâmetro Pydantic vira o
    schema da tool e é validado pelo SDK, `Client(server)` em memória para testes.
  - `convert` na `application`, `export_texture` adiado para a SPEC-010, `generate_texture(spec: TextureSpec)`,
    regras de caminho e formato do texto como descritos no Escopo.
  - CA5 e CA6 são manuais (dev, no Claude Desktop): a SPEC fica em `Review` até a confirmação.
- 2026-12-13, implementação:
  - `adapters/mcp/paths.py` (`PathPolicy`) e `server.py` (`build_server(service, policy)`, para os testes injetarem
    um workdir temporário). Erros de `TextureGenError` viram `ToolError` (mensagem para o modelo, sem traceback).
  - Testes: `tests/unit/adapters/mcp/test_paths.py` (CA4, inclusive symlink para fora) e
    `tests/integration/test_mcp_server.py` (`Client` em memória: CA1–CA4; um teste via subprocess stdio).
  - O comando do README foi testado do Windows (`wsl.exe -e /usr/bin/env ... uv run ... texgen-mcp`): `initialize`
    devolve as `instructions` e `tools/list`, as 7 tools. Falta abrir no Claude Desktop (CA5/CA6).
  - A folha de prévia de um bloco 16×16 tem ~19 KB em base64; o texto do resumo, ~300 caracteres.
