# SPEC-035 — Lâminas com nervuras

- **Status:** Review
- **Fase:** 3
- **Depende de:** SPEC-022, SPEC-028, SPEC-033
- **Pacotes afetados:** `src/texture_gen/domain/compose.py`, `src/texture_gen/core/compose/web.py`,
  `src/texture_gen/application/drawing_guide.md`

## Contexto
Asa de morcego, barbatana, folha, vela, crista e pé de pato têm a mesma construção: nervuras e uma pele esticada entre elas,
numa caixa de espessura 0. Hoje dá para improvisar com `polygon` e `line`, mas a borda recortada e a luz são contadas pixel a pixel, e o
outro lado da lâmina precisa ser desenhado de novo ao contrário.

## Objetivo
O Claude diz onde passam as nervuras; a ferramenta estica a pele entre elas e pinta os dois lados.

## Escopo
- Nova forma `web`, em qualquer tela (item, bloco ou face de uma peça).
- `through` em `LayerSpec`: pinta também a face oposta, virada, para o desenho atravessar a lâmina.

## Fora de escopo
- Escolher o número ou o lugar das nervuras; asas prontas.

## Interface
```python
class Web(DomainModel):               # LayerSpec.shape
    type: Literal["web"]
    ribs: tuple[tuple[PixelPoint, ...], ...]   # 2+ nervuras, vizinha a vizinha, da raiz à ponta
    tones: str                        # pele, da raiz à borda, em caracteres de legend
    rib: str = ""                     # nervura, da raiz à ponta; vazio: só a pele
    dip: float = 0.25                 # quanto a borda entra entre duas pontas, de 0 a 1
    edge: Literal["smooth", "ragged"] = "smooth"

class LayerSpec(DomainModel):
    through: bool = False
```

## Regras e comportamento
- Entre cada par de nervuras vizinhas, a pele vai das raízes até uma curva entre as pontas. `dip` 0 é reto; 1 chega às raízes.
- `tones` se divide da raiz à borda. `.` não pinta: `"..d"` só escurece a borda.
- `ragged` corta a borda em dentes irregulares de até 3 pixels, sempre os mesmos para as mesmas nervuras.
- Caixas com um lado 0 são lâminas: pixels vazios nelas não dão aviso de face sem pintura.
- As nervuras vão por cima da pele, com 1 pixel, e as pontas passam da borda.
- `through` pede `part` e uma das seis faces. Vale para qualquer forma.

## Critérios de aceite
- [x] CA1 Toda nervura aparece inteira, sem buracos, da raiz à ponta.
- [x] CA2 A pele não tem buracos entre as nervuras e não passa da linha entre as pontas.
- [x] CA3 `dip` maior dá menos pele; `ragged` muda só a borda e é sempre igual.
- [x] CA4 Nervuras espelhadas dão uma forma espelhada (até 1,5% de diferença, por arredondamento na borda).
- [x] CA5 `through` numa caixa de espessura 0 dá, pixel a pixel, o mesmo desenho visto dos dois lados.
- [x] CA6 Uma só nervura, nervura de um ponto ou `through` sem face dão erro que diz o que mudar.

## Testes
Unit em `core/compose/web.py`; golden de uma asa e uma folha.

## Notas
- Nome geral de propósito: barbatana é só um dos usos.
