# SPEC-002 — Cor e paletas

- **Status:** Todo
- **Fase:** 1
- **Depende de:** SPEC-001
- **Pacotes afetados:** `src/texture_gen/core/color/`

## Contexto
Paleta é o que mais define a "cara de Minecraft": poucos tons por material, organizados em *ramps* (escuro → claro)
com *hue shift* (sombras mais frias/saturadas, luzes mais quentes). A quantização da referência também depende disso.

## Objetivo
Funções puras de conversão de cor, geração de ramps, extração de paleta e quantização, todas em OKLab.

## Escopo
- `oklab.py`: `srgb_to_oklab(arr)`, `oklab_to_srgb(arr)` (vetorizados, `float32`), `delta_e(a, b)`.
- `ramp.py`: `build_ramp(base: Color, steps: int, hue_shift: float, contrast: float) -> list[Color]`.
- `extract.py`: `extract_palette(img, max_colors, ignore_alpha_below=128) -> Palette` (k-means em OKLab com seed fixa, implementado em NumPy, ou median-cut).
- `quantize.py`: `quantize(img, palette, dither: Literal["none"] = "none") -> RGBAImage` (pixel → cor mais próxima em OKLab). Sem dithering na v1, porque o estilo Minecraft não usa.
- `presets.py`: presets nomeados (`vanilla_stone`, `vanilla_wood_oak`, `vanilla_dirt`, `vanilla_iron`, `vanilla_gold`, `vanilla_diamond`, `vanilla_grass`…)
  definidos como ramps (cores escolhidas manualmente, não copiadas de arquivos do jogo).
- `resolve.py`: `resolve_palette(spec: PaletteSpec, img: RGBAImage | None, rng) -> Palette` (combina preset + accents + extração).

## Fora de escopo
- Aplicar sombreamento na imagem (SPEC-007).

## Regras e comportamento
- O ramp é ordenado do mais escuro ao mais claro (por L em OKLab).
- O `hue_shift` gira o matiz em direções opostas nas pontas (sombra → frio, luz → quente), proporcional à distância do tom base.
- O ramp nunca gera preto puro `#000000` nem branco puro `#FFFFFF`, salvo pedido explícito.
- Pixels com alfa < 128 são tratados como transparentes (alfa 0) e ignorados na extração.
- A extração é determinística para a mesma imagem e o mesmo `max_colors`.

## Critérios de aceite
- [ ] CA1 Ida e volta sRGB → OKLab → sRGB com erro ≤ 1 por canal (Hypothesis).
- [ ] CA2 `build_ramp(..., steps=5)` retorna 5 cores com L estritamente crescente.
- [ ] CA3 Com `hue_shift>0`, o matiz da cor mais escura difere do base no sentido "frio", e o da mais clara no sentido "quente".
- [ ] CA4 `quantize` nunca produz cores fora da paleta (Hypothesis).
- [ ] CA5 `extract_palette(img, 6)` retorna ≤ 6 cores, e o resultado é idêntico entre duas execuções.
- [ ] CA6 Todo preset tem de 3 a 6 tons e nenhum preto ou branco puro.

## Testes
Unit, propriedade e um golden com uma imagem de gradiente quantizada.
