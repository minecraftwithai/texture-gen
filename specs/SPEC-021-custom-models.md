# SPEC-021 — Mobs, fase 3: moldes novos e export para o Blockbench

- **Status:** Review
- **Fase:** 3
- **Depende de:** SPEC-020
- **Pacotes afetados:** `src/texture_gen/domain/` (`model.py`, `compose.py`, `report.py`),
  `src/texture_gen/core/model/` (`pack.py`, `bbmodel.py`), `src/texture_gen/pipeline/`,
  `src/texture_gen/application/`, `src/texture_gen/adapters/mcp/server.py`

## Contexto
Um mob que não existe precisa de um molde que não existe. O Claude descreve as caixas a partir da imagem e da
descrição; a ferramenta distribui as faces no atlas, pinta (SPEC-020) e mostra em 3D. O molde precisa sair da
ferramenta num formato aberto: o `.bbmodel` do Blockbench, programa gratuito que a comunidade usa para modelos de
Minecraft e que exporta depois para mod Java ou add-on Bedrock (a próxima etapa do usuário, com ações e lógica).

## Objetivo
`ComposeSpec.model` aceita um `ModelSpec` escrito na spec, com UV automático, e toda entidade composta (molde vanilla ou
novo) grava também `<nome>.bbmodel` com a textura embutida.

## Escopo
- `ComposeSpec.model: str | ModelSpec`.
- `CubeSpec.uv` opcional e `ModelSpec.texture_width/height` opcionais: o empacotador (`core/model/pack.py`) coloca
  cada caixa (pegada `(2d+2w) × (d+h)`) em prateleiras, da mais alta para a mais baixa, e escolhe o menor atlas da
  lista `64×32, 64×64, 128×64, 128×128, 256×128, 256×256` em que tudo cabe.
- Validação do molde: nomes de parte únicos e em snake_case; até 64 cubos; cubo com dois lados zero → erro; UV
  explícito fora do atlas ou sobreposto a outra face (salvo partes `overlay`) → erro que nomeia as duas caixas; não
  cabe em 256×256 → erro.
- **Export `.bbmodel`** (`core/model/bbmodel.py`, função pura que devolve o JSON): `meta.format_version '5.0'`,
  `model_format 'modded_entity'`, `box_uv true`, `resolution`, `elements` (cubos com `from`, `to`, `origin`,
  `uv_offset`, `mirror_uv`, `inflate` e as seis faces), `outliner` (um grupo por parte, com `origin`, `rotation` e os
  cubos), `textures` (a textura em `data:image/png;base64`). UUIDs determinísticos (`uuid5` do nome).
- O service grava `<nome>.bbmodel` e o `TextureResult` ganha `model_path`; o MCP devolve o caminho.
- `list_models` mostra também como escrever um molde novo (exemplo mínimo) nas instruções do servidor.

## Fora de escopo
- Animações, poses e bones aninhados (todas as partes ficam na raiz).
- Importar `.bbmodel` existente (fica para depois; o formato de saída já permite).

## Interface
```python
def pack_uvs(model: ModelSpec) -> ModelSpec          # todos os uv e o tamanho preenchidos
def check_model(model: ModelSpec) -> None            # SpecError com o problema
def to_bbmodel(model: ModelSpec, texture_png: bytes, name: str) -> dict[str, Any]
```

## Regras e comportamento
- O molde resolvido (com UVs) vai para o `.spec.json`, então reproduzir a spec dá o mesmo atlas.
- Empacotamento determinístico (empate pela ordem das partes e cubos).
- O `.bbmodel` é JSON estável (chaves ordenadas).

## Critérios de aceite
- [x] CA1 `pack_uvs` não sobrepõe faces, respeita UVs explícitos e escolhe o menor atlas da lista.
- [x] CA2 `check_model` rejeita nomes repetidos, cubos degenerados, UV fora do atlas, sobreposição e excesso de cubos,
  com mensagens que dizem o que corrigir.
- [x] CA3 Spec `compose` com `ModelSpec` gera textura, prévia 3D e report; o `.spec.json` reproduz os bytes.
- [x] CA4 `to_bbmodel`: JSON com `format_version 5.0`, um elemento por cubo, um grupo por parte, `uv_offset` igual ao
  do molde e a textura embutida que decodifica para o PNG gerado.
- [x] CA5 `generate_texture` de entidade (molde vanilla ou novo) devolve `model_path` com o `.bbmodel`.
- [ ] CA6 (manual, dev) O `.bbmodel` abre no Blockbench com as caixas e a textura no lugar.

## Testes
Unit (empacotador, validação do molde, bbmodel), integração (service e MCP).

## Notas
- O sistema de coordenadas do molde já é o do Blockbench (SPEC-020), então o export não converte eixos.
- 2026-12-20, implementação (Review: falta só o CA6, manual, no Blockbench):
  - `core/model/pack.py` (`pack_uvs`, `check_model`, `resolve_model`) e `core/model/bbmodel.py` (`to_bbmodel`).
  - O molde novo é empacotado em `resolve_spec`, então o `.spec.json` já guarda os `uv` e o tamanho do atlas, e
    reproduzir a spec dá os mesmos bytes.
  - Com tamanho de atlas dado na spec, o empacotador não troca de tamanho: um `uv` explícito fora dele chega ao
    `check_model`, que diz qual caixa corrigir.
  - Faces do Blockbench: `north` = frente (−z), `south` = costas, `east` = direita do mob (+x), `west` = esquerda,
    `up`/`down`. `from`/`to` sem o `inflate` (o Blockbench aplica o campo `inflate`).
  - A escala da prévia 3D passou a usar o maior lado do mob (altura, largura ou profundidade): mobs largos e
    baixos, como o caranguejo dos testes, estouravam o limite de 1024 px da folha.
  - Moldes vanilla também ganham `.bbmodel` (CA5), o que ajuda a conferir a geometria no Blockbench.
