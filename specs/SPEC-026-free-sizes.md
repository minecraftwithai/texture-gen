# SPEC-026 — Tamanhos livres

- **Status:** Review
- **Fase:** 3
- **Depende de:** SPEC-001, SPEC-009, SPEC-025
- **Pacotes afetados:** `src/texture_gen/domain/` (`spec.py`, `sizes.py`, `sprite.py`), `src/texture_gen/core/preview/`,
  `src/texture_gen/core/model/pack.py`, `src/texture_gen/core/validation/`, `src/texture_gen/adapters/mcp/server.py`

## Contexto
Itens e blocos só aceitam 16, 32 ou 64. O usuário pediu para tirar o limite, mas dando prioridade aos tamanhos que o
próprio Minecraft usa. Contados no jogo instalado (26.4.1):

| Tipo | Tamanhos do jogo |
|---|---|
| Itens | 16 (829 texturas), 32 (7) |
| Blocos | 16 (1274), 32 (47), 64 (1) |
| Mobs | 64×64 (377), 32×32, 64×32, 128×128, 128×64... até 256×256 |

## Objetivo
Qualquer tamanho é aceito, e quem pede sem dizer o tamanho recebe o do jogo.

## Escopo
- `size` aceita qualquer inteiro a partir de 1. O padrão continua 16.
- Aviso `UNUSUAL_SIZE` quando o tamanho não é um dos do jogo para aquele tipo, com o tamanho sugerido.
- Pixel art importada e desenhos do jogo podem passar de 64 pixels.
- Moldes novos de mob tentam 512×512 e 1024×1024 depois de 256×256.
- As prévias continuam cabendo em 1024 pixels, seja qual for o tamanho da textura.

## Fora de escopo
- Itens e blocos que não sejam quadrados.
- Aumentar uma textura pronta (borra ou só repete pixels).

## Interface
```python
# domain/sizes.py
MAX_SIZE = 4096                       # o maior PNG que a ferramenta lê de volta
GAME_SIZES: dict[TextureKind, tuple[int, ...]] = {ITEM: (16, 32), BLOCK: (16, 32, 64)}

class TextureSpec:
    size: int = Field(default=16, ge=1, le=MAX_SIZE)
```

## Regras e comportamento
- O único teto é técnico: 4096, o maior PNG que `load_image` aceita. Não é uma regra de estilo.
- `UNUSUAL_SIZE` é `info` até 128 e `warning` acima disso ou quando o lado de um bloco não é múltiplo de 16 (o jogo reduz
  a qualidade à distância de **todos** os blocos quando um deles não é). Nunca impede a geração.
- Prévia: textura maior que o painel é reduzida por um passo inteiro (1 pixel a cada N), e o rótulo diz `1:N`. As
  coordenadas escritas continuam as da textura.
- Importar pixel art: sem `pixels`, a medida automática vale até 128 pixels por lado. Com `pixels`, até 256. Imagem sem
  grade, com poucas cores exatas e até 256 pixels, é lida como desenho no tamanho real.
- Mobs seguem `texture_width`/`texture_height` do molde, até 4096.

## Critérios de aceite
- [x] CA1 `size` 16, 24, 48, 128, 256 e 512 geram um PNG do tamanho pedido, com prévia de até 1024 pixels.
- [x] CA2 16 e 32 não dão aviso; 48 dá `info`; 256 e bloco de 24 dão `warning`. O texto cita os tamanhos do jogo.
- [x] CA3 Sem `size`, sai 16.
- [x] CA4 Um desenho de 100 pixels ampliado é importado com os mesmos pixels.
- [x] CA5 Um molde que não cabe em 256×256 sai em 512×512.
- [x] CA6 `size` 0 ou acima de 4096 dá erro que cita o limite.
- [x] CA7 Um item desenhado em 512×512 fica pronto em menos de 10 s.

## Testes
Unit (avisos, redução da prévia, empacotamento), integração (gerar em cada tamanho) e `perf` para o CA7.

## Notas
- **Implementação** (2026-12-30): um item de 512×512 com prévia na mão levou 3,2 s. Molde novo aceita até 256 caixas (eram 64).
- O limite de múltiplos de 16 vem do `SpriteLoader` do jogo ("limits mip level").
- Decisão: avisar em vez de proibir. Pacotes de textura em alta resolução usam 128 ou mais, e o jogo os aceita.
