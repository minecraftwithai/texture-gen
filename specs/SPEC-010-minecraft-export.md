# SPEC-010 — Export para o Minecraft

- **Status:** Review
- **Fase:** 4
- **Depende de:** SPEC-001, SPEC-029, SPEC-031
- **Pacotes afetados:** `src/texture_gen/infra/exporter/`, `src/texture_gen/domain/` (`export.py`, `spec.py`),
  `src/texture_gen/application/service.py`, `src/texture_gen/adapters/mcp/server.py`

## Contexto
A textura só é útil dentro do mod. Gerar os JSONs na mão é repetitivo e propenso a erro.

## Objetivo
Escrever PNGs e JSONs na estrutura de `assets/` de um mod Java (Fabric/NeoForge), sem sobrescrever nada sem permissão.

## Escopo
- Estrutura:
  ```
  <root>/assets/<modid>/
    textures/item/<name>.png            (+ .png.mcmeta, se animada)
    textures/block/<name>.png | <name>_top.png | <name>_side.png ...
    textures/entity/<name>.png          (+ _emissive.png)
    models/item/<name>.json
    models/block/<name>.json
    items/<name>.json                   (Minecraft 1.21.4 em diante)
    blockstates/<name>.json
    lang/en_us.json                     (soma, não sobrescreve)
  ```
- Modelos:
  - item: `{"parent": "minecraft:item/generated", "textures": {"layer0": "<modid>:item/<name>"}}`; ferramentas usam
    `item/handheld`. O `parent` e o `display` vêm de `in_hand`.
  - item 3D (SPEC-031): `models/item/<name>.json` com as caixas. Com `icon`, `items/<icon>.json` escolhe o desenho plano ou o
    modelo 3D conforme o lugar, como a luneta do jogo.
  - bloco: `cube_all` (uma face), `cube_column` (`side` e `top`, ex.: tronco), `cube_bottom_top` (e `bottom`), `orientable`
    (e `front`, que gira com o jogador).
  - item do bloco: `items/<name>.json` aponta para `<modid>:block/<name>`.
- Blockstate: `"variants": {"": ...}`; `facing` em blocos com frente; `axis` em troncos, quando pedido (`block_state`), porque
  o código do bloco precisa ter essa propriedade.
- `lang/en_us.json`: `item.<modid>.<name>` / `block.<modid>.<name>` com nome legível (`cyan_ore` → `Cyan Ore`) ou o
  `display_name` pedido, preservando as chaves e a ordem existentes. Mobs: `entity.<modid>.<name>`.
- Tool `export_texture` no MCP: recebe o nome de uma textura já gerada.
- `ExportResult` lista os arquivos criados, alterados e ignorados, e as notas do que falta fazer no código.
- `overwrite: bool = False`, `dry_run: bool = False`.

## Fora de escopo
- Registro do item, bloco ou mob no código Java, tabela de loot, receita e tags.
- O modelo 3D do mob: ele é código Java; o Blockbench o exporta a partir do `.bbmodel`.

## Interface
```python
class ExportSpec(DomainModel):
    modid: str
    root: Path                          # a pasta resources do mod
    overwrite: bool = False
    dry_run: bool = False
    display_name: str | None = None
    block_state: Literal["auto", "simple", "axis", "facing"] = "auto"
    item_definitions: bool = True       # items/<name>.json; false antes do Minecraft 1.21.4

class TextureService:
    def export_texture(self, name: str, export: ExportSpec) -> ExportResult: ...
```

## Regras e comportamento
- **Template Method**: `Exporter.export()` define o fluxo (texturas → modelos → definições → lang); cada tipo implementa
  a sua parte.
- `root` precisa existir. Vale a pasta do projeto, `src/main/resources`, `assets` ou `assets/<modid>`: a certa é usada.
- Arquivo que já existe e é igual: não é tocado nem listado como alterado. Diferente: `skipped`, a menos que `overwrite`.
- Exceção segura: `items/<icon>.json` escrito por esta ferramenta para o desenho plano é trocado pelo que escolhe entre o
  plano e o 3D, sem `overwrite`, porque nada do usuário se perde.
- `lang` existente e inválido (JSON quebrado): erro, sem escrever nada.
- Tudo é montado e conferido antes do primeiro arquivo ser escrito: um erro não deixa o mod pela metade.
- Notas no resultado, quando for o caso: bloco com transparência parcial em versões antigas, mob que precisa de modelo no
  código, item que precisa ser registrado.

## Critérios de aceite
- [x] CA1 Export de item e de bloco `cube_all` gera exatamente os arquivos esperados (testado em `tmp_path`).
- [x] CA2 JSON escrito com indentação de 2 espaços, UTF-8 e newline final.
- [x] CA3 Arquivo existente e diferente + `overwrite=False` ⇒ ignorado e listado em `skipped`.
- [x] CA4 `lang` existente mantém as chaves antigas e adiciona a nova.
- [x] CA5 `dry_run` não escreve nada e retorna o plano.
- [x] CA6 `modid` inválido (fora de `^[a-z0-9_.-]+$`) gera erro.
- [x] CA7 Tronco, bloco com frente, textura animada, mob e item 3D com ícone geram os arquivos com o mesmo formato dos do jogo.
- [x] CA8 Um erro no meio do caminho não deixa nenhum arquivo escrito.

## Testes
Unit + integração em `tmp_path`, com snapshot dos JSONs.

## Notas
- SPEC-011: o contrato já existe. `Exporter` (Protocol em `application/ports.py`) e `ExportResult`
  (`domain/export.py`: `created`, `updated`, `skipped`). `TextureService(exporter=...)` delega o `export` para ele.
- 2026-12-30: atualizada com o formato do jogo 26.4.1 (`items/`), animação e itens 3D. `format_version` virou
  `item_definitions`: a única diferença entre as versões que importa aqui.
- 2026-12-30: `ExportResult` ganhou `root`, `unchanged` e `notes`. `spec.export` passou a valer: com ele, o `generate` também
  escreve no mod. Se a escrita falha no meio, o que já foi escrito é desfeito.
