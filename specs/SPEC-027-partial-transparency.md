# SPEC-027 — Transparência parcial

- **Status:** Review
- **Fase:** 3
- **Depende de:** SPEC-022, SPEC-025
- **Pacotes afetados:** `src/texture_gen/domain/` (`compose.py`, `patch.py`), `src/texture_gen/core/` (`compose`,
  `postprocess`, `sprite`, `preview`, `validation`), `src/texture_gen/pipeline/stages.py`

## Contexto
Num desenho feito do zero, cada pixel é cheio ou vazio. Vidro colorido, gelo, fantasma e slime precisam de pixels meio
transparentes. No jogo, 71 blocos usam isso (vidros, gelos, rachaduras) e nenhum item.

## Objetivo
O Claude escreve a transparência na cor (`#RRGGBBAA`), ela chega ao PNG como foi escrita e a prévia mostra o que há atrás.

## Escopo
- Cores da `legend`, de `materials` e dos `edits` aceitam alfa.
- Texturas do jogo e pixel art importada mantêm o alfa.
- Prévias (pixels, slot, cubo, mob, mão) misturam a cor com o fundo.

## Fora de escopo
- `mode='reference'` e `convert_image`: continuam com pixel cheio ou vazio.
- Configurar a camada de renderização de um mob no código Java do mod.

## Interface
```jsonc
{"legend": {"g": "#7fd6ff66"},                       // vidro azul com 40% de opacidade
 "materials": {"ghost": {"color": "#dfe8ff80"}}}     // todos os tons do material com o mesmo alfa
```

## Regras e comportamento
- Um pixel desenhado **substitui** o da camada de baixo, com a cor e o alfa escritos. As camadas não se misturam: o que se
  escreve é o que sai no PNG.
- Alfa `00` na legenda é erro: para esvaziar, use `.` ou uma camada `erase`.
- O pós-processamento trabalha com a cor cheia e devolve o alfa de cada pixel no fim. Um pixel que o contorno cria é cheio.
- `palette_compliance`, `coverage`, cores e silhueta contam todo pixel visível (alfa maior que 0).
- Prévia 3D: em cada pixel da tela aparecem o ponto cheio mais próximo e, por cima, o ponto transparente mais próximo que
  esteja na frente dele.
- Aviso `FAINT_PIXELS` (`info`) quando há pixels com alfa menor que 26 (10%): o jogo descarta os quase invisíveis.
- No Minecraft 26, o jogo percebe sozinho que a textura tem transparência parcial. Em versões antigas, o bloco precisa ser
  registrado como translúcido no código; o export (SPEC-010) lembra disso.

## Critérios de aceite
- [x] CA1 Uma cor `#RRGGBBAA` da legenda sai igual no PNG, com e sem pós-processamento.
- [x] CA2 Um material com alfa mantém o alfa em todos os tons.
- [x] CA3 `item/...` ou `block/red_stained_glass` como `sprite` sai igual ao do jogo, com alfa.
- [x] CA4 A prévia de um pixel com 50% é a média entre a cor e o fundo, no slot, no cubo, no mob e na mão.
- [x] CA5 `patch_texture` aceita `#RRGGBBAA`.
- [x] CA6 Texturas sem alfa parcial não mudam um byte (goldens iguais).

## Testes
Unit por módulo, integração com um vidro e um fantasma, goldens atuais.

## Notas
- Decisão: substituir em vez de misturar. Misturar criaria cores fora da legenda, que ninguém escreveu.
