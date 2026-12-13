# SPEC-010 — Export para o Minecraft

- **Status:** Todo
- **Fase:** 4
- **Depende de:** SPEC-001
- **Pacotes afetados:** `src/texture_gen/infra/exporter/`

## Contexto
A textura só é útil dentro do mod. Gerar os JSONs na mão é repetitivo e propenso a erro.

## Objetivo
Escrever PNGs e JSONs na estrutura de `assets/` de um mod Java (Fabric/NeoForge), sem sobrescrever nada sem permissão.

## Escopo
- Estrutura:
  ```
  <root>/assets/<modid>/
    textures/item/<name>.png
    textures/block/<name>.png | <name>_top.png | <name>_side.png ...
    models/item/<name>.json
    models/block/<name>.json
    blockstates/<name>.json
    lang/en_us.json        (merge, não sobrescreve)
  ```
- Modelos:
  - item: `{"parent": "minecraft:item/generated", "textures": {"layer0": "<modid>:item/<name>"}}`; ferramentas usam `item/handheld`.
  - bloco: `cube_all` (uma face), `cube_column` (top/side, ex.: tronco), `cube_bottom_top`, `orientable` (front).
  - item do bloco: `{"parent": "<modid>:block/<name>"}`.
- Blockstate simples (`"variants": {"": {"model": ...}}`).
- `lang/en_us.json`: adiciona `item.<modid>.<name>` / `block.<modid>.<name>` com nome legível (`cyan_ore` → `Cyan Ore`), preservando as chaves existentes.
- **Template Method**: `Exporter.export()` define o fluxo (paths → texturas → modelos → lang); `ItemExporter`/`BlockExporter` implementam as partes específicas.
- `ExportResult` lista os arquivos criados, alterados e ignorados.
- Flags: `overwrite: bool = False`, `dry_run: bool = False`.

## Fora de escopo
- Registro do item/bloco no código Java (não é asset). Pode virar um gerador de snippet no futuro.
- Novos formatos de "item model definition" de versões recentes: **confirmar com o Context7 qual formato a versão-alvo do Minecraft usa** e tornar o formato configurável (`export.format_version`).

## Critérios de aceite
- [ ] CA1 Export de item e de bloco `cube_all` gera exatamente os arquivos esperados (testado em `tmp_path`).
- [ ] CA2 JSON escrito com indentação de 2 espaços, UTF-8 e newline final.
- [ ] CA3 Arquivo existente + `overwrite=False` ⇒ ignorado e listado em `skipped`.
- [ ] CA4 `lang` existente mantém as chaves antigas e adiciona a nova.
- [ ] CA5 `dry_run` não escreve nada e retorna o plano.
- [ ] CA6 `modid` inválido (fora de `^[a-z0-9_.-]+$`) gera `ExportError`.

## Testes
Unit + integração em `tmp_path`, com snapshot dos JSONs.

## Notas
- SPEC-011: o contrato já existe. `Exporter` (Protocol em `application/ports.py`) e `ExportResult`
  (`domain/export.py`: `created`, `updated`, `skipped`). `TextureService(exporter=...)` delega o `export` para ele.
