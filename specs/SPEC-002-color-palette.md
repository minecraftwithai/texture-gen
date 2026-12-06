# SPEC-002 — Cor e paletas

- **Status:** Done
- **Fase:** 1
- **Depende de:** SPEC-001
- **Pacotes afetados:** `src/texture_gen/core/color/`, `src/texture_gen/domain/color.py` (`Palette`)

## Contexto
Paleta é o que mais define a "cara de Minecraft": poucos tons por material, organizados em *ramps* (escuro → claro)
com *hue shift* (sombras mais frias/saturadas, luzes mais quentes). A quantização da referência também depende disso.

## Objetivo
Funções puras de conversão de cor, geração de ramps, extração de paleta e quantização, todas em OKLab.

## Escopo
- `domain/color.py`: `Palette(DomainModel)` com `ramps: tuple[tuple[Color, ...], ...]` (cada ramp escuro → claro,
  ≥ 1 cor) e a propriedade `colors` (cores únicas, na ordem dos ramps). Os ramps são preservados porque a SPEC-007
  (`apply_light`, `outline=darken_base`) e a SPEC-005 (geradores por índice de ramp) precisam deles.
- `oklab.py`: `srgb_to_oklab(arr)`, `oklab_to_srgb(arr)` (vetorizados, `float32`), `delta_e(a, b)` (distância
  euclidiana em OKLab, ΔE_OK, com broadcasting).
- `ramp.py`: `build_ramp(base: Color, steps: int, hue_shift: float = 0.08, contrast: float = 1.0) -> list[Color]`.
- `extract.py`: `extract_palette(img, max_colors, ignore_alpha_below=128) -> Palette` (k-means em OKLab, em NumPy,
  com inicialização *farthest-point* determinística).
- `quantize.py`: `quantize_indices(img, palette) -> NDArray[np.int16]` (índice em `palette.colors`, `-1` onde é
  transparente) e `quantize(img, palette, dither: Literal["none"] = "none") -> RGBAImage` (pixel → cor mais próxima
  em OKLab). Sem dithering na v1, porque o estilo Minecraft não usa.
- `presets.py`: presets nomeados (`vanilla_stone`, `vanilla_wood_oak`, `vanilla_dirt`, `vanilla_iron`, `vanilla_gold`,
  `vanilla_diamond`, `vanilla_grass`…) definidos como ramps (cores escolhidas manualmente, não copiadas de arquivos
  do jogo). Registry: `register_preset(name)` (decorator), `get_preset(name)`, `list_presets()`.
- `resolve.py`: `resolve_palette(spec: PaletteSpec, img: RGBAImage | None = None, *, default_max_colors: int = 8)
  -> Palette` (combina preset + accents + extração).

## Fora de escopo
- Aplicar sombreamento na imagem (SPEC-007).
- Escolher o default de `max_colors` por tipo de textura (builder da SPEC-011).

## Regras e comportamento
- O ramp é ordenado do mais escuro ao mais claro (por L em OKLab). O base fica no índice `(steps - 1) // 2`.
- `contrast` escala a amplitude de L do ramp (1.0 = padrão; deve ser > 0). L fica limitado a [0.15, 0.95].
- O `hue_shift` (em voltas: 0.08 ≈ 29° nas pontas) gira o matiz em direções opostas nas pontas, proporcional à
  distância do tom base: sombras em direção a uma âncora fria (azul, h ≈ 264° em OKLCh) e luzes em direção a uma
  âncora quente (amarelo, h ≈ 70°), sem passar da âncora. Cores quase sem croma praticamente não mudam.
- A croma é reduzida até a cor caber no gamut sRGB. O ramp nunca gera preto puro `#000000` nem branco puro
  `#FFFFFF`, salvo pedido explícito.
- Pixels com alfa < 128 são tratados como transparentes (alfa 0) e ignorados na extração e na quantização.
  O resultado da quantização tem alfa binário (0 ou 255).
- A extração é determinística para a mesma imagem e o mesmo `max_colors` (sem sorteio). Os clusters extraídos viram
  ramps agrupados por matiz (cores quase sem croma formam um grupo próprio), cada grupo ordenado por L.
- `resolve_palette`: ordem dos ramps preset → accents (`build_ramp` de cada `RampSpec`) → extraídos. Nos extraídos, o
  `ramp_hue_shift` gira o matiz das pontas de cada grupo como no `build_ramp`, sem acrescentar cores (total ≤
  `max_colors`). Erros (`SpecError`, mensagem acionável): preset desconhecido (lista os disponíveis), `extract=True`
  sem imagem, ou spec sem nenhuma fonte de cor.

## Critérios de aceite
- [x] CA1 Ida e volta sRGB → OKLab → sRGB com erro ≤ 1 por canal (Hypothesis).
- [x] CA2 `build_ramp(..., steps=5)` retorna 5 cores com L estritamente crescente.
- [x] CA3 Com `hue_shift>0`, o matiz da cor mais escura difere do base no sentido "frio", e o da mais clara no sentido "quente".
- [x] CA4 `quantize` nunca produz cores fora da paleta (Hypothesis).
- [x] CA5 `extract_palette(img, 6)` retorna ≤ 6 cores, e o resultado é idêntico entre duas execuções.
- [x] CA6 Todo preset tem de 3 a 6 tons e nenhum preto ou branco puro.

## Testes
Unit, propriedade e um golden com uma imagem de gradiente quantizada (`tests/golden/color/gradient_quantized.png`).
A infraestrutura de golden fica em `tests/conftest.py`: opção `--update-golden` e fixture que compara pixels (não
bytes) com o PNG versionado.

## Notas
- 2026-12-06: lacunas da versão original resolvidas antes da implementação (aprovado pelo dev): tipo `Palette`,
  default de `contrast`, saída do `rng` de `resolve_palette` (a extração é determinística por regra), parâmetro
  `default_max_colors`, `quantize_indices` para a SPEC-007 e registry de presets.
- Implementação (2026-12-06): o golden `color/gradient_quantized` foi revisado visualmente (ampliado 16×) antes de ser
  versionado, assim como as amostras dos presets e dos ramps gerados. Além dos 7 presets pedidos, entraram
  `vanilla_deepslate` e `vanilla_netherrack`, que a SPEC-005 usa como base do `ore`. Helpers de teste ficam em
  `tests/helpers/` (`pythonpath = ["tests"]` no pytest).
