# SPECs — texture-gen

Cada SPEC é uma unidade entregável: escopo fechado, interface definida e critérios de aceite que viram testes.
**A SPEC é a fonte da verdade**: se a implementação precisar divergir, atualize a SPEC primeiro.

Arquitetura geral: [`../PLAN.md`](../PLAN.md).

## Índice e status

| SPEC | Título | Fase | Depende de | MVP | Status |
|---|---|---|---|---|---|
| [000](SPEC-000-bootstrap.md) | Bootstrap do projeto | 0 | — | ✅ | Done |
| [001](SPEC-001-domain-models.md) | Modelos de domínio | 1 | 000 | ✅ | Done |
| [002](SPEC-002-color-palette.md) | Cor e paletas | 1 | 001 | ✅ | Done |
| [003](SPEC-003-image-io-preprocess.md) | I/O e pré-processamento | 1 | 001 | ✅ | Done |
| [004](SPEC-004-downscale.md) | Downscale | 2 | 002, 003 | ✅ | Done |
| [005](SPEC-005-procedural-generators.md) | Geradores procedurais (blocos) | 3 | 002 | parcial (stone, ore) | Superseded (022) |
| [006](SPEC-006-item-shapes.md) | Formas de item | 3 | 002, 007 | — | Superseded (022) |
| [007](SPEC-007-postprocess.md) | Pós-processamento | 2 | 002 | ✅ | Done |
| [008](SPEC-008-validation.md) | Validação e métricas | 2 | 001, 002 | ✅ | Done |
| [009](SPEC-009-preview.md) | Prévias | 2 | 001, 002 | ✅ | Done |
| [010](SPEC-010-minecraft-export.md) | Export Minecraft | 4 | 001, 029, 031 | — | Review |
| [011](SPEC-011-pipeline-service.md) | Pipeline e TextureService | 4 | 003–009 | ✅ | Done |
| [012](SPEC-012-cli.md) | CLI `texgen` | 5 | 011 | — | Todo |
| [013](SPEC-013-mcp-server.md) | MCP server | 5 | 011 | ✅ | Review |
| [014](SPEC-014-claude-skill.md) | Skill do Claude | 5 | 012 | — | Todo |
| [015](SPEC-015-docs.md) | Documentação MkDocs | 6 | 000 | — | Todo |
| [016](SPEC-016-vanilla-base.md) | Base vanilla (recolorir texturas do jogo) | 3 | 002, 009, 011, 013 | — | In progress |
| [017](SPEC-017-entity-vanilla.md) | Mobs, fase 1: recolorir texturas de entidade vanilla | 3 | 016, 008, 009, 011, 013 | — | Review |
| [018](SPEC-018-compose.md) | Criação por camadas e materiais vanilla (`compose`) | 3 | 002, 007, 008, 009, 011, 016 | — | Done |
| [019](SPEC-019-reference-guide.md) | Imagem de referência como guia da criação | 3 | 018, 003, 008, 009, 013 | — | Done |
| [020](SPEC-020-entity-compose.md) | Mobs, fase 2: pintar texturas novas em moldes vanilla | 3 | 017, 018, 019 | — | Review |
| [021](SPEC-021-custom-models.md) | Mobs, fase 3: moldes novos e export para o Blockbench | 3 | 020 | — | Review |
| [022](SPEC-022-free-drawing.md) | Desenho livre em grade e fim dos geradores procedurais | 3 | 018, 019, 020, 011, 013 | — | Review |
| [023](SPEC-023-bands-compare.md) | Faixas calculadas e comparação com o jogo | 3 | 022 | — | Done |
| [024](SPEC-024-in-hand-preview.md) | Prévia do item na mão | 3 | 009, 020, 023 | — | Done |
| [025](SPEC-025-editable-drawings.md) | Importar pixel art e editar desenhos prontos | 3 | 016, 022 | — | Review |
| [026](SPEC-026-free-sizes.md) | Tamanhos livres | 3 | 001, 009, 025 | — | Review |
| [027](SPEC-027-partial-transparency.md) | Transparência parcial | 3 | 022, 025 | — | Review |
| [028](SPEC-028-tapered-shapes.md) | Formas que engrossam e afinam | 3 | 022, 023, 027 | — | Review |
| [029](SPEC-029-animated-textures.md) | Texturas animadas | 3 | 016, 022, 026 | — | Review |
| [030](SPEC-030-import-models.md) | Abrir modelos do Blockbench | 3 | 021, 025, 026 | — | Review |
| [031](SPEC-031-hand-models.md) | Itens 3D para a mão | 3 | 021, 024, 030 | — | Review |
| [032](SPEC-032-chat-images.md) | Imagens do Chat | 5 | 013, 025 | — | Review |
| [033](SPEC-033-linked-parts.md) | Peças ligadas, repetidas e espelhadas | 3 | 020, 021, 030 | — | Review |
| [034](SPEC-034-whole-part-painting.md) | Pintura da peça inteira | 3 | 022, 033 | — | Review |
| [035](SPEC-035-ribbed-webs.md) | Lâminas com nervuras | 3 | 022, 028, 033 | — | Review |
| [036](SPEC-036-minecraft-versions.md) | Versão do Minecraft (1.20.1) | 4 | 010, 016, 031 | — | Review |
| [037](SPEC-037-block-models.md) | Blocos com modelo | 4 | 021, 031, 033, 036 | — | Review |
| [038](SPEC-038-plants.md) | Plantas | 4 | 022, 036, 037 | — | Review |
| [039](SPEC-039-worn-armor.md) | Armadura vestida | 4 | 020, 021, 024, 034, 036 | — | Review |
| [040](SPEC-040-particles.md) | Partículas | 4 | 022, 026, 029, 036 | — | Review |
| [041](SPEC-041-gui-pieces.md) | Peças de interface | 4 | 022, 026, 036 | — | Review |
| [042](SPEC-042-screens.md) | Telas montadas | 4 | 041 | — | Review |

Status possíveis: `Todo` → `In progress` → `Review` → `Done` (ou `Blocked`, com motivo; `Superseded`, com a SPEC que substitui).

## Ordem sugerida
`000 → 001 → 002 → 003 → 004 → 007 → 008 → 009 → 005 (stone, ore) → 011 → 013` (**MVP**)
`→ 016 → 017 → 018 → 019 → 020 → 021 → 022 → 023 → 024 → 025 → 026 → 027 → 028 → 029 → 030 → 031 → 010 → 032 → 033 → 034 → 035 → 036 → 037 → 038 → 039 → 040 → 041 → 042 → 012 → 014 → 015` (a 022 substitui a 005 e a 006)

## Template

```markdown
# SPEC-XXX — Título

- **Status:** Todo
- **Fase:** N
- **Depende de:** SPEC-…
- **Pacotes afetados:** `src/texture_gen/...`

## Contexto
Por que isto existe e que problema resolve.

## Objetivo
O que estará pronto ao final (1 a 3 frases).

## Escopo
- Inclui …

## Fora de escopo
- …

## Interface
Assinaturas públicas (Python), formatos de entrada e saída.

## Regras e comportamento
Detalhes de algoritmo, defaults, casos de borda e erros.

## Critérios de aceite
- [ ] CA1 …  (cada critério vira pelo menos um teste)

## Testes
Unit, propriedade, golden e integração esperados.

## Notas
Decisões, alternativas descartadas, links.
```

## Definição de pronto (vale para toda SPEC)
- [ ] Critérios de aceite cobertos por testes que passam.
- [ ] `uv run ruff check .`, `uv run ruff format --check .` e `uv run mypy src` limpos.
- [ ] Docstrings nas APIs públicas novas.
- [ ] Status atualizado nesta tabela e na SPEC.
- [ ] Sem quebrar `tests/test_architecture.py`.
