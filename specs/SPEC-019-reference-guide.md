# SPEC-019 — Imagem de referência como guia da criação

- **Status:** Done
- **Fase:** 3
- **Depende de:** SPEC-018, SPEC-003, SPEC-008, SPEC-009, SPEC-013
- **Pacotes afetados:** `src/texture_gen/domain/` (`compose.py`, `report.py`, novo `reference.py`),
  novo `src/texture_gen/core/reference/`, `src/texture_gen/core/validation/`, `src/texture_gen/core/preview/`,
  `src/texture_gen/pipeline/`, `src/texture_gen/application/service.py`, `src/texture_gen/adapters/mcp/server.py`

## Contexto
No modo `reference` a imagem vira a textura (uma foto reduzida). O usuário quer outra coisa: que a criação **siga** a
imagem (cores, partes, silhueta) mas seja desenhada no estilo do jogo, com os materiais da SPEC-018. Para isso o
Claude precisa (1) saber que cores e regiões a imagem tem, com números que possa citar na spec, e (2) ver o resultado
ao lado da imagem, com uma medida de quão perto ficou.

## Objetivo
Analisar a imagem em grupos de cor numerados, usar esses grupos na spec `compose` (cor de material e forma por
região) e comparar o resultado com a referência na prévia e no relatório.

## Escopo
- **Análise** (`TextureService.analyze_reference` e ferramenta MCP `analyze_reference`):
  - prepara a imagem como no modo `reference` (fundo, recorte; SPEC-003);
  - agrupa as cores visíveis em `colors` grupos (k-means em OKLab, determinístico), numerados por área (0 = o maior);
  - devolve cada grupo (`index`, `color`, `share`) e grava uma prévia: imagem preparada, mapa de grupos (cada pixel
    pintado com a cor do grupo) e amostras com o número de cada grupo.
- **Na spec `compose`**:
  - `ComposeSpec.reference: ReferenceGuide | None`: `path`, `background`, `crop`, `padding` (como o `ReferenceSpec`)
    e `colors` (2–16, padrão 6);
  - `MaterialSpec.color` aceita `"ref:N"`: a cor do grupo N;
  - forma `region` `{type: "region", colors: [N, ...], x?, y?, width?, height?}`: os pixels onde a imagem, encaixada
    no retângulo (padrão: a tela toda), é de um desses grupos (voto por área em cada pixel da textura).
- **Comparação**:
  - prévia: com `reference`, uma linha a mais `REFERENCE | RESULT` (a imagem preparada e o resultado, mesma escala);
  - métrica `reference_distance`: média, sobre os pixels visíveis do resultado, da distância OKLab à cor de grupo mais
    próxima (0 = só cores da imagem);
  - itens: `silhouette_iou` com a silhueta da imagem (métrica que já existe, SPEC-008);
  - regra `OFF_REFERENCE_COLORS` (aviso) quando `reference_distance` passa de `MAX_REFERENCE_DISTANCE`.
- **MCP**: ferramenta `analyze_reference(image_path, colors=6, kind='item')`; as instruções descrevem o fluxo
  "analisar → compor com `ref:N` e `region` → comparar".

## Fora de escopo
- Segmentação semântica ("isto é a cabeça"): o Claude decide olhando a prévia da análise.
- Moldes de mob (SPEC-020): lá a forma `region` funciona dentro de uma face.

## Interface
```python
# domain/reference.py
class ReferenceColor(DomainModel): index: int; color: Color; share: float
class ReferenceAnalysis(DomainModel):
    path: Path; colors: tuple[ReferenceColor, ...]; preview_path: Path

# core/reference/
def cluster_colors(img: RGBAImage, k: int) -> tuple[list[Color], NDArray[np.int16]]   # labels -1 = fundo
def fit_labels(labels: NDArray[np.int16], height: int, width: int, k: int) -> NDArray[np.int16]
def reference_distance(img: RGBAImage, colors: Sequence[Color]) -> float
```

## Regras e comportamento
- `ref:N` sem `reference` → erro de validação; `N` ≥ número de grupos → `SpecError` que diz quantos grupos há.
- `region` sem `reference` → erro de validação; grupo inexistente → `SpecError`; região vazia → `SpecError` da camada.
- Encaixe: a imagem preparada é esticada para o retângulo; cada pixel da textura recebe o grupo com mais área naquela
  célula (o fundo conta como "nenhum").
- Determinismo: k-means com inicialização fixa (mesma imagem e `colors` = mesmos grupos e mesma numeração).
- `kind='block'` mantém a imagem inteira (sem recorte de sujeito), como no modo `reference`.

## Critérios de aceite
- [ ] CA1 `cluster_colors` numera por área, é determinístico e marca o fundo como −1.
- [ ] CA2 `analyze_reference` devolve os grupos e grava a prévia; a ferramenta MCP faz o mesmo.
- [ ] CA3 `ref:N` vira a cor do grupo N; erros acionáveis sem `reference` ou com N fora do intervalo.
- [ ] CA4 `region` reproduz a forma da imagem: numa imagem sintética (círculo vermelho sobre fundo azul), a região do
  vermelho tem IoU ≥ 0.9 com o círculo reduzido.
- [ ] CA5 Prévia com a linha `REFERENCE | RESULT`; report com `reference_distance` (e `silhouette_iou` em item).
- [ ] CA6 `OFF_REFERENCE_COLORS` aparece quando as cores fogem da imagem e some quando usam `ref:N`.
- [ ] CA7 Determinismo da spec com referência (mesmos bytes).

## Testes
Unit (clustering, encaixe, distância, domínio), pipeline, integração (service e MCP) e golden da prévia da análise.

## Notas
- O k-means reaproveita a inicialização determinística de `core/color/extract.py`.
- 2026-12-20, implementação:
  - `core/reference/` (`clusters.py`: `cluster_colors`, `fit_labels`, `reference_distance`; `sheet.py`:
    `analysis_sheet`); etapa `AnalyzeReference` entre `preprocess` e `resolve_palette` (o pipeline guiado tem
    `load_reference → preprocess → analyze_reference → ...`, porque o recorte do fundo é o mesmo da SPEC-008).
  - Os grupos são numerados por área (empate pela cor em hex), então `ref:0` é sempre a cor dominante.
  - O k-means é o da SPEC-002 (`kmeans_centers`, agora público), sobre as cores únicas de uma amostra de até
    256 px de lado; os rótulos são calculados na imagem inteira.
  - `fit_labels` decide cada pixel pela maioria de área (somas acumuladas), com empate para o fundo: bordas finas
    da imagem não viram pixels soltos.
  - Erros de `ref:N` inexistente aparecem como `GenerationError` da etapa `resolve_palette`, com a `SpecError`
    como causa (é o contrato do `Pipeline`), e a mensagem diz quantos grupos a imagem tem.
  - A fonte da prévia ganhou o caractere `%`; a folha usa `REF:N` em maiúsculas porque a fonte só tem maiúsculas.
  - `OFF_REFERENCE_COLORS` vale para todos os tipos, inclusive `entity` (a SPEC-020 usa referência em mobs).
