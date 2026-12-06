# SPEC-012 — CLI `texgen`

- **Status:** Todo
- **Fase:** 5
- **Depende de:** SPEC-011
- **Pacotes afetados:** `src/texture_gen/adapters/cli/`

## Contexto
A CLI é a interface do Claude Code (via skill) e de humanos. Precisa de saída legível **e** de modo JSON para máquinas.

## Objetivo
App Typer fino que só traduz argumentos → `TextureService` → saída.

## Escopo
Comandos:

| Comando | Descrição |
|---|---|
| `texgen generate SPEC.json [--out DIR] [--json]` | Gera textura e prévia, e imprime o resumo do report |
| `texgen convert IMAGE --kind item\|block --name N [--size 16] [--max-colors 6] [--method edge_aware]` | Atalho do modo referência sem escrever spec (monta a spec internamente) |
| `texgen patch TEXTURE.png --edits EDITS.json` | Aplica edição de pixels |
| `texgen validate TEXTURE.png --kind item\|block [--json]` | Valida textura existente |
| `texgen export OUTDIR/<name> --modid M --root PATH [--overwrite] [--dry-run]` | Exporta para o mod |
| `texgen schema` | Imprime o JSON Schema da spec |
| `texgen generators [--json]` | Lista geradores e parâmetros |
| `texgen palettes [--json]` | Lista presets |
| `texgen --version` | Versão |

- `--json`: imprime **só** JSON em stdout (logs vão para stderr).
- Exit codes: `0` ok, `1` erro de spec/entrada, `2` erro interno, `3` validação com issues `error` (quando `--strict`).

## Critérios de aceite
- [ ] CA1 Cada comando tem teste com `typer.testing.CliRunner`.
- [ ] CA2 `--json` produz JSON válido e nada além dele em stdout.
- [ ] CA3 Spec inválida ⇒ exit 1 e mensagem apontando o campo.
- [ ] CA4 O adapter não contém lógica de negócio (revisão + teste de arquitetura).
- [ ] CA5 `texgen convert` de uma fixture gera os mesmos bytes que `texgen generate` com a spec equivalente.

## Testes
Integração via `CliRunner`.
