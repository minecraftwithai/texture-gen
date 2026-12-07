# SPEC-007 — Pós-processamento (regras de estilo Minecraft)

- **Status:** Done
- **Fase:** 2
- **Depende de:** SPEC-002
- **Pacotes afetados:** `src/texture_gen/core/postprocess/`, `src/texture_gen/core/patch.py`,
  `src/texture_gen/domain/patch.py` (`PixelEdit`)

## Contexto
Depois do downscale (ou da geração), a imagem precisa "parecer Minecraft": contorno coerente, luz consistente, sem
pixels soltos, paleta respeitada e, nos blocos, emenda perfeita.

## Objetivo
Operações puras e composáveis, cada uma ligada/desligada e parametrizada pela `PostSpec`.

## Escopo
- `remove_orphans(img, min_size=1, wrap=False)`: pixel isolado (sem vizinho 4-conectado da mesma cor) assume a cor majoritária dos vizinhos. Para alfa: remove pixels opacos isolados e fecha buracos de 1 px.
- `outline(img, mode, palette=None, color=None)` (itens): `none` | `darken_base` (contorno = tom mais escuro do ramp do pixel vizinho interno) | `single` (a cor `color`). Contorno **interno** de 1 px: os pixels opacos da borda da silhueta viram contorno, sem mudar o tamanho.
- `apply_light(img, palette, direction)`: desloca 1 nível do ramp para cima nas bordas voltadas para a luz e 1 para baixo nas opostas (usa o mapa de índices da quantização, `quantize_indices`).
- `make_seamless(img, method, palette)` (blocos): `wrap_blend` (corrige as bordas usando a vizinhança envolvida) ou `mirror_fix`. Com garantia de não introduzir cores fora da paleta.
- `clamp_palette(img, palette)`: reaplica a quantização como último passo.
- `apply_patch(img, pixels: list[PixelEdit])` em `core/patch.py`: edição pontual (x, y, cor ou `transparent`).
- `domain/patch.py`: `PixelEdit {x: int ≥ 0, y: int ≥ 0, color: Color | "transparent"}`, só cores opacas.

## Fora de escopo
- Métricas e julgamento de qualidade (SPEC-008).
- Montar a ordem das operações a partir da `PostSpec` (builder da SPEC-011).

## Regras e comportamento
- Ordem padrão (definida no builder da SPEC-011): `remove_orphans → outline → apply_light → make_seamless (bloco) → clamp_palette`.
- Toda operação preserva `(size, size, 4)` e o alfa binário.
- `outline` nunca usa preto puro, a não ser que `single="#000000"` seja pedido explicitamente.
- `remove_orphans`: componentes 4-conectados da mesma cor com ≤ `min_size` pixels assumem a cor mais frequente entre
  os vizinhos opacos (empate → ordem cima, esquerda, direita, baixo). Alfa: pixel opaco sem vizinho opaco vira
  transparente; pixel transparente com os 4 vizinhos opacos é preenchido com a cor mais frequente deles.
  `wrap=True` (blocos seamless) trata as bordas opostas como vizinhas. Recolorir um órfão nunca cria outro órfão,
  então uma passada sequencial elimina todos e a operação é idempotente.
- `outline`:
  - Borda da silhueta: pixel opaco com vizinho 4-conectado transparente ou fora do canvas (o contorno aparece em
    toda a volta, mesmo onde o objeto encosta no canvas). Partes de 1 a 2 px de largura viram só contorno.
  - `darken_base`: cor = tom mais escuro do ramp mais frequente entre os vizinhos opacos que não são borda (empate →
    menor índice de ramp); sem esse vizinho, o ramp do próprio pixel. Exige `palette`.
  - `single`: cor = `color` (opaca). Exige `color`.
- `apply_light(img, palette, direction, wrap=False)`: quantiza para a paleta. Pixels da silhueta (vizinho
  4-conectado transparente, ou fora do canvas quando `wrap=False`) são onde fica o contorno: **não mudam** e contam
  como borda para os vizinhos de dentro. Para os demais pixels opacos, olha os vizinhos 4-conectados do lado da luz
  (`top_left`: cima e esquerda; `top`: cima; `left`: esquerda) e do lado oposto. Vizinho de outro ramp ou da
  silhueta do lado da luz ⇒ sobe 1 nível do ramp; do lado oposto ⇒ desce 1; nos dois ⇒ não muda. Limitado às pontas
  do ramp. Vale para itens (o anel logo dentro do contorno) e para bordas entre materiais (ex.: minério na pedra).
  `wrap=True` (blocos seamless) trata as bordas opostas como vizinhas.
- `make_seamless`:
  - `wrap_blend`: em OKLab, mistura as `SEAM_BAND = 2` colunas/linhas de cada lado da emenda com o par do lado
    oposto (peso 1/2 na borda, 1/4 na seguinte; primeiro no eixo x, depois no y), só onde os dois pixels são opacos,
    e quantiza o resultado para a paleta.
  - `mirror_fix`: a última coluna e a última linha viram cópia da primeira (só cores já presentes).
- Cor do `single` fora da paleta: o `clamp_palette` final a trocaria pela mais próxima. Quem monta a paleta
  (SPEC-011) deve incluir `outline_color` como um ramp de 1 cor.
- `apply_patch`: coordenada fora do canvas ⇒ `SpecError` com o índice do edit.

## Critérios de aceite
- [x] CA1 `remove_orphans` elimina 100% dos pixels isolados de uma fixture com ruído salt-and-pepper e não altera regiões ≥ 2 px.
- [x] CA2 Depois de `outline("darken_base")`, todo pixel opaco adjacente ao transparente pertence ao conjunto de tons mais escuros.
- [x] CA3 Depois de `make_seamless`, a métrica de tiling (SPEC-008) ≥ limiar em 20 seeds aleatórias de ruído.
- [x] CA4 Depois do pipeline de pós-processamento, nenhuma cor fica fora da paleta (propriedade).
- [x] CA5 `apply_patch` com coordenada fora do canvas gera `SpecError`.
- [x] CA6 Operações idempotentes onde fizer sentido (`clamp_palette`, `remove_orphans` aplicado 2× = 1×).

## Testes
Unit + propriedade + golden antes/depois.

O CA3 usa o `tiling_score` da SPEC-008 com o limiar `SEAMLESS_MIN` (0.9), sobre ruído suave não periódico em 20
seeds. Até a SPEC-008, usava uma métrica provisória definida nos testes.

## Notas
- 2026-12-06: lacunas resolvidas antes da implementação (aprovado pelo dev): contorno **interno** (escolha do dev,
  porque o recorte da SPEC-003 deixa o objeto encostado no canvas e o contorno externo sumiria ali), paleta nas
  assinaturas de `outline`/`apply_light`/`make_seamless`, regras de luz, órfãos e emenda, métrica provisória para o
  CA3, `PixelEdit` no domínio e a nota sobre `outline_color` para a SPEC-011.
- 2026-12-06, revisão visual dos goldens (duas regras revistas, aprovadas pelo dev):
  - `apply_light`: na versão aprovada, a silhueta contava como borda iluminável. Com `outline → apply_light`, a luz
    clareava o próprio contorno no lado de cima/esquerda (nível 0 → 1) e o miolo ficava sem sombreamento, porque o
    contorno é do mesmo ramp. Agora a silhueta não muda e conta como borda para o anel de dentro. Um teste de
    regressão garante que o contorno continua no tom mais escuro depois da luz.
  - `wrap_blend`: a versão aprovada misturava a imagem com ela mesma deslocada meia largura, o que copiava partes do
    centro (ex.: o minério) para as bordas como "fantasmas". Agora mistura só 2 linhas de cada lado da emenda com o
    par do lado oposto. Fica bem mais próximo do original; sobra um leve listrado perto da emenda, causado pela
    quantização da mistura.
  - A métrica provisória do CA3 deu 1.000 nas 20 seeds para as duas versões do `wrap_blend`: ela satura e não
    distingue qualidade. A escolha foi visual; o `tiling_score` da SPEC-008 precisa ser mais exigente.
- 2026-12-06 (SPEC-008): CA3 revalidado com o `tiling_score` oficial. `wrap_blend` e `mirror_fix` passam nas 20
  seeds, e o ruído de entrada tem média abaixo de 0.9. A métrica provisória (`tests/helpers/tiling.py`) foi removida.
