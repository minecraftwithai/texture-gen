# SPEC-013 — MCP server `texgen-mcp`

- **Status:** Todo
- **Fase:** 5
- **Depende de:** SPEC-011
- **Pacotes afetados:** `src/texture_gen/adapters/mcp/`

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
  - `generate_texture(spec: dict)` → texto (report JSON resumido + caminhos) **+ imagem da folha de prévia**
  - `convert_image(image_path, kind, name, size=16, max_colors=6)` → igual ao anterior (atalho)
  - `patch_texture(texture_path, edits)` → report + imagem
  - `validate_texture(texture_path, kind)` → report
  - `export_texture(output_dir, modid, root, overwrite=False, dry_run=False)` → lista de arquivos
- Erros de domínio retornam como erro de tool com mensagem acionável (sem stack trace).
- Workdir configurável por variável de ambiente `TEXGEN_WORKDIR` (padrão `~/texture-gen-out`).
- **Segurança:** caminhos de leitura e escrita resolvidos e restritos a diretórios permitidos (`TEXGEN_ALLOWED_DIRS`, padrão: workdir + diretório home do usuário). Recusa path traversal.

## Fora de escopo
- Transporte HTTP/remoto (pós-v1).

## Critérios de aceite
- [ ] CA1 `uv run texgen-mcp` inicia e responde a `list_tools` (teste com o cliente em memória do SDK, se existir, ou via subprocess stdio).
- [ ] CA2 `generate_texture` retorna conteúdo de texto **e** de imagem PNG.
- [ ] CA3 Spec inválida ⇒ erro de tool com o campo problemático na mensagem.
- [ ] CA4 Caminho fora dos diretórios permitidos ⇒ recusado.
- [ ] CA5 O README tem o trecho de `claude_desktop_config.json` testado manualmente no Claude Desktop (checklist no PR).
- [ ] CA6 Teste manual de ponta a ponta: no Claude Desktop, pedir "um minério ciano em pedra, 16x16" e receber a prévia na conversa.

## Testes
Integração com o cliente MCP + checklist manual.
