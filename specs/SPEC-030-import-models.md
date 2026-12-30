# SPEC-030 — Abrir modelos do Blockbench

- **Status:** Review
- **Fase:** 3
- **Depende de:** SPEC-021, SPEC-025, SPEC-026
- **Pacotes afetados:** `src/texture_gen/domain/model.py`, `src/texture_gen/core/model/` (`uv.py`, `importer.py`,
  `bbmodel.py`), `src/texture_gen/application/service.py`, `src/texture_gen/adapters/mcp/server.py`

## Contexto
A ferramenta cria um `.bbmodel`, mas não abre um. Quem já tem um modelo pronto, ou mexeu no que a ferramenta fez, precisa
descrever tudo de novo. A clava "igual à do ogro" também precisou de um script que tirou a clava do modelo do ogro.

## Objetivo
O Claude abre um `.bbmodel`, vê as partes e a textura, e continua dali: repinta, muda ou aproveita uma parte.

## Escopo
- Tool `import_model`: lê o `.bbmodel`, guarda o modelo e a textura com um nome e devolve as partes e a prévia em 3D.
- `compose.model` aceita esse nome, e a textura vira um `sprite` com o mesmo nome.
- `parts`: importar só algumas partes, com uma textura menor só delas.
- Ao gerar, o `.bbmodel` de saída é o arquivo original com a textura nova: grupos, animações e nomes ficam.

## Fora de escopo
- Malhas (`mesh`), que não existem nos mobs do jogo: são ignoradas, com aviso.
- Criar ossos dentro de ossos em modelos novos.
- Arquivos `.geo.json` (Bedrock) e modelos `.json` de blocos.

## Interface
```python
class CubeSpec:
    size: tuple[float, float, float]                     # agora aceita frações
    faces: dict[CubeFace, FaceUV] | None = None          # UV por face; null: UV em caixa

class ModelSpec:
    shared_uv: bool = False                              # caixas podem mostrar os mesmos pixels
    source: ModelSource | None = None                    # cópia do .bbmodel de origem e qual textura

class TextureService:
    def import_model(self, path: Path, name: str, parts: tuple[str, ...] = (),
                     texture: str | None = None) -> ModelImport: ...
```

## Regras e comportamento
- Cada grupo com caixas vira uma parte. Grupos dentro de grupos são achatados: a parte recebe a posição e a rotação somadas,
  e a prévia sai igual.
- Uma caixa com rotação própria vira uma parte, `<grupo>_<caixa>`. Caixas fora de grupos também.
- Nomes viram snake_case; repetidos ganham `_2`, `_3`.
- UV em caixa e UV por face são aceitos, com espelho. Face virada (`uv` invertida) é lida e mostrada virada.
- A textura vem de dentro do arquivo. Com mais de uma, vale a que cobre mais faces, ou a citada em `texture`; as outras são listadas.
- Textura com resolução maior que a do projeto: o molde usa a escala da textura.
- Textura com mais cores do que a legenda comporta é reduzida às cores mais próximas, com aviso.
- Modelo sem textura: dá para pintar do zero.
- As partes e a cópia do arquivo ficam em `<workdir>/_models/`. A spec salva leva o molde completo e se refaz sem esses
  arquivos; nesse caso o `.bbmodel` é montado de novo, sem as animações, e o relatório avisa (`MODEL_SOURCE_MISSING`).
- Um modelo importado não passa pela regra de "caixas que dividem pixels": modelos prontos reaproveitam pedaços da textura.

## Critérios de aceite
- [x] CA1 Um `.bbmodel` feito pela ferramenta, importado e gerado de novo sem mudança, dá a mesma textura e a mesma prévia.
- [x] CA2 Grupos dentro de grupos com rotação dão os mesmos pontos 3D do Blockbench (conta feita à parte no teste).
- [x] CA3 UV por face, com e sem espelho, mostra cada face no lugar certo.
- [x] CA4 Animações, grupos e nomes do arquivo original continuam no arquivo de saída.
- [x] CA5 `parts: ["club"]` do ogro dá só a clava, com uma textura menor e a mesma aparência.
- [x] CA6 Arquivo que não é `.bbmodel`, sem caixas ou com parte desconhecida dá erro claro.

## Testes
Unit (transformações, UV, nomes), integração (ida e volta) e um `.bbmodel` de teste gerado por código.

## Notas
- O formato foi conferido em projetos salvos pelo Blockbench 5 (`meta.format_version` 5.0) e no formato 4 (sem `groups`).
- 2026-12-30: caixa com tamanho em frações, textura maior que a do projeto ou faces apagadas não cabe na UV em caixa: vira UV por
  face, com o mesmo desenho.
- 2026-12-30: ida e volta conferida com o ogro (21 partes) e com ele animado (9 animações): textura, prévia e arquivo iguais.
