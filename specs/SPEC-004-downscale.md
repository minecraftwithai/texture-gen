# SPEC-004 — Downscale

- **Status:** Todo
- **Fase:** 2
- **Depende de:** SPEC-002, SPEC-003
- **Pacotes afetados:** `src/texture_gen/core/downscale/`

## Contexto
É a etapa mais crítica do modo referência. Reduzir de ~1024 para 16 com interpolação comum (bilinear/lanczos) gera
cores intermediárias e borrão. Pixel art precisa que cada pixel final tenha uma cor **representativa** da sua região.

## Objetivo
Um conjunto de estratégias de downscale intercambiáveis (**Strategy** + **Registry**), com uma padrão de boa qualidade para itens e outra para blocos.

## Escopo
- `base.py`: Protocol `Downscaler.__call__(img: RGBAImage, size: int, palette: Palette | None) -> RGBAImage` + registry `get_downscaler(name)`.
- Estratégias:
  - `nearest`: baseline (amostra o centro de cada célula).
  - `box`: média em OKLab por célula (bom para texturas de bloco "ruidosas").
  - `mode`: divide em células `size×size`. Em cada célula, quantiza para a paleta e escolhe a **cor mais frequente**; a transparência vence se o alfa cobrir > 50% da célula.
  - `edge_aware` (**padrão para itens**): como `mode`, mas detecta bordas (gradiente de alfa/luminância). Em células de borda, prioriza a cor do contorno, preservando a silhueta e linhas finas (lâmina de espada, cabo).
- A paleta (se fornecida) é aplicada **durante** o downscale e não depois, para evitar cores intermediárias.

## Fora de escopo
- Pós-processamento de estilo (SPEC-007).

## Regras e comportamento
- A grade usa limites de célula com `numpy.linspace` (lida com dimensões não divisíveis).
- Saída com alfa binário (0 ou 255).
- Padrão: `item → edge_aware`, `block → box` seguido de quantização.

## Critérios de aceite
- [ ] CA1 Toda estratégia retorna `(size, size, 4)` `uint8` para entradas de 17 a 4096 px (Hypothesis).
- [ ] CA2 Uma imagem já em 16×16 ampliada ×64 com nearest volta **idêntica** com `mode` e `edge_aware`.
- [ ] CA3 Uma linha diagonal de 1/16 da largura numa imagem 1024×1024 continua conectada (8-conectividade) após `edge_aware`, mas pode quebrar com `box`. O teste documenta a diferença.
- [ ] CA4 Com paleta, nenhum pixel de saída fica fora dela.
- [ ] CA5 O alfa de saída é sempre 0 ou 255.
- [ ] CA6 Nome desconhecido no registry gera `SpecError` listando as opções.

## Testes
Unit + propriedade + golden (fixture "espada sintética" 1024 → 16 com cada estratégia, com os PNGs versionados em `tests/golden/downscale/`).
