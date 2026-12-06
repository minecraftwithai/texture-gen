# SPEC-004 — Downscale

- **Status:** Done
- **Fase:** 2
- **Depende de:** SPEC-002, SPEC-003
- **Pacotes afetados:** `src/texture_gen/core/downscale/`

## Contexto
É a etapa mais crítica do modo referência. Reduzir de ~1024 para 16 com interpolação comum (bilinear/lanczos) gera
cores intermediárias e borrão. Pixel art precisa que cada pixel final tenha uma cor **representativa** da sua região.

## Objetivo
Um conjunto de estratégias de downscale intercambiáveis (**Strategy** + **Registry**), com uma padrão de boa qualidade para itens e outra para blocos.

## Escopo
- `base.py`: Protocol `Downscaler.__call__(img: RGBAImage, size: int, palette: Palette | None = None) -> RGBAImage`
  + registry: `register_downscaler(name)` (decorator), `get_downscaler(name)`, `list_downscalers()` e
  `default_method(kind)` (`item → edge_aware`, `block → box`), que o builder da SPEC-011 usa para `method="auto"`.
- Estratégias:
  - `nearest`: baseline (amostra o centro de cada célula).
  - `box`: média em OKLab por célula (bom para texturas de bloco "ruidosas").
  - `mode`: divide em células `size×size`. Em cada célula, quantiza para a paleta e escolhe a **cor mais frequente**; a transparência vence se o alfa cobrir > 50% da célula.
  - `edge_aware` (**padrão para itens**): como `mode`, mas detecta bordas (gradiente de alfa/luminância). Em células de borda, prioriza a cor do contorno, preservando a silhueta e linhas finas (lâmina de espada, cabo).
- A paleta (se fornecida) é aplicada **durante** o downscale e não depois, para evitar cores intermediárias.

## Fora de escopo
- Pós-processamento de estilo (SPEC-007).
- Uso do `DownscaleSpec.preserve_edges` e resolução de `method="auto"` (builder da SPEC-011).

## Regras e comportamento
- A grade usa limites de célula com `numpy.linspace` em cada eixo (lida com dimensões não divisíveis e com entradas
  `H × W` não quadradas). Exige `H, W ≥ size`; menor que isso ⇒ `ReferenceImageError` acionável.
- Saída com alfa binário (0 ou 255); pixels transparentes saem `(0, 0, 0, 0)`.
- Padrão: `item → edge_aware`, `block → box` seguido de quantização.
- `nearest`: alfa do pixel central ≥ 128. `box`: média do alfa ≥ 128; a cor é a média em OKLab só dos pixels opacos.
  Com paleta, as duas quantizam o resultado (`quantize`).
- `mode` e `edge_aware`, votação por célula entre os pixels opacos (alfa ≥ 128):
  - com paleta, cada pixel vota no índice da cor mais próxima (`quantize_indices`) e a saída é essa cor;
  - sem paleta, cada pixel vota no seu *bin* de cor (RGB com 16 níveis por canal) e a saída é a média em OKLab dos
    pixels do bin vencedor na célula (rápido em 4096², determinístico e exato quando a célula é uniforme).
  - Desempate: menor índice da paleta ou do bin.
- `edge_aware`:
  - Pixels de borda, na resolução original: pixels opacos com vizinho 4-conectado transparente (silhueta) ou com
    diferença de L em OKLab ≥ 0.08 para algum vizinho (linha interna). Fora da imagem não conta como transparente.
  - Todos os pixels opacos votam, mas cada pixel de borda vale `EDGE_WEIGHT = 4` votos (os demais valem 1). Assim o
    contorno vence quando é parte relevante da célula, sem engolir partes finas que têm cor própria (guarda, pomo).
  - Alfa: a célula fica opaca se ≥ 1/3 dela for opaca (no `mode`, > 50% transparente ⇒ transparente). Isso preserva
    linhas finas e a ponta da silhueta, ao custo de engrossar 1 px em diagonais.

## Critérios de aceite
- [x] CA1 Toda estratégia retorna `(size, size, 4)` `uint8` para entradas de 17 a 4096 px (Hypothesis).
- [x] CA2 Uma imagem já em 16×16 ampliada ×64 com nearest volta **idêntica** com `mode` e `edge_aware`.
- [x] CA3 Uma linha diagonal de 1/16 da largura numa imagem 1024×1024 continua conectada (8-conectividade) após `edge_aware`, mas pode quebrar com `box`. O teste documenta a diferença.
- [x] CA4 Com paleta, nenhum pixel de saída fica fora dela.
- [x] CA5 O alfa de saída é sempre 0 ou 255.
- [x] CA6 Nome desconhecido no registry gera `SpecError` listando as opções.

## Testes
Unit + propriedade + golden (fixture "espada sintética" 1024 → 16 com cada estratégia, com e sem paleta, com os PNGs
versionados em `tests/golden/downscale/`). A espada é gerada por código em `tests/fixtures/images.py` (lâmina
diagonal, guarda, cabo e contorno escuro, com antialiasing).

## Notas
- 2026-12-06: lacunas resolvidas antes da implementação (aprovado pelo dev): votação por bins sem paleta (k-means
  descartado por ser lento em referências grandes), regra concreta do `edge_aware`, alfa do `box`/`nearest`,
  desempate, entradas não quadradas e menores que `size`, e as funções do registry.
- Implementação (2026-12-06):
  - CA3, medido: numa diagonal de 45° alinhada com a grade, uma faixa de 64 px (1/16) **não** quebra com `box`; ele
    também a mantém conectada em todos os deslocamentos testados. Onde o `box` falha (faixa de 32 px passando entre os
    centros das células), ele não fragmenta a linha: ela some inteira, assim como no `mode`. O `edge_aware` a mantém
    conectada em todos os casos. Os testes documentam os dois comportamentos.
  - Regra do `edge_aware` revista (pedido do dev, depois de revisar os goldens): a primeira versão fazia as células de
    borda (≥ 5% de pixels de borda) votarem **só** com os pixels de borda. Na espada sintética, partes com menos de 2
    células de espessura (guarda, pomo) viravam quase só cor de contorno. Passou a ser voto com peso: pixel de borda
    vale 4, os demais 1. Pesos de 1 a 4 dão resultados quase iguais na espada (guarda dourada, contorno escuro no lado
    de baixo da lâmina); a partir de 6 a guarda volta a escurecer, e um peso muito alto reproduz a regra antiga. O 4 é o
    menor valor inteiro com folga que ainda faz o contorno vencer quando ele é parte relevante da célula (o teste
    de silhueta empata com 2). Goldens da espada revisados visualmente (ampliados 16×) depois da mudança.
