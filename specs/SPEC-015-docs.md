# SPEC-015 — Documentação (MkDocs)

- **Status:** Todo
- **Fase:** 6 (o esqueleto pode entrar logo após a SPEC-000)
- **Depende de:** SPEC-000
- **Pacotes afetados:** `docs/`, `mkdocs.yml`

## Contexto
A documentação serve a três públicos: quem instala, quem usa (inclusive configurar o Claude) e quem desenvolve.

## Objetivo
Site MkDocs + Material com referência de API automática (mkdocstrings), guias e ADRs.

## Escopo
- `mkdocs.yml`: tema `material` (modo claro/escuro, busca, `navigation.sections`, `content.code.copy`), plugin `mkdocstrings[python]` (estilo Google), `strict: true`.
- Páginas:
  - `index.md`: o que é, as duas formas de uso, imagem de exemplo (antes/depois).
  - `getting-started.md`: instalação com uv (espelha o README).
  - `concepts/`: `texture-spec.md`, `modes.md`, `pipeline.md`, `minecraft-style.md`.
  - `guides/`: `claude-desktop.md` (MCP), `claude-code.md` (skill), `cli.md`, `reference-images.md` (como gerar boas referências em outra IA), `exporting-to-mod.md`.
  - `reference/`: `api.md` (mkdocstrings de `texture_gen.application` e `texture_gen.domain`), `spec-schema.md` (gerado de `texgen schema` por um script/hook), `cli.md`, `mcp-tools.md`.
  - `adr/`: `0001-oklab.md`, `0002-layered-architecture.md`, `0003-python-315-and-optional-rembg.md` e `template.md`.
  - `contributing.md`: fluxo por SPEC, padrões de código, como atualizar goldens.
- Avaliar o **Zensical** (sucessor do Material for MkDocs) e registrar a decisão num ADR.

## Critérios de aceite
- [ ] CA1 `uv run mkdocs build --strict` sem warnings.
- [ ] CA2 A referência de API renderiza as docstrings do `TextureService` e da `TextureSpec`.
- [ ] CA3 A página do schema é gerada a partir do código (sem cópia manual).
- [ ] CA4 Os guias do Claude Desktop e do Claude Code têm passo a passo testado.

## Testes
`mkdocs build --strict` executado na suíte (marcador `docs`) ou no pre-commit manual.
