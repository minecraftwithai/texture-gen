# SPEC-033 — Peças ligadas, repetidas e espelhadas

- **Status:** Review
- **Fase:** 3
- **Depende de:** SPEC-020, SPEC-021, SPEC-030
- **Pacotes afetados:** `src/texture_gen/domain/model.py`, `src/texture_gen/core/model/`,
  `src/texture_gen/core/preview/`, `src/texture_gen/application/drawing_guide.md`

## Contexto
Cada peça de um modelo fica solta: o Claude calcula à mão onde cada uma termina depois de girada. Uma cauda de 9 gomos são
9 peças com seno e cosseno; uma asa são duas listas de caixas com o sinal de x trocado. Os monstros com cauda, pescoço
e tentáculos só saíram com scripts fora da ferramenta (47 peças, 211 caixas), o que não dá para fazer pelo Chat.

## Objetivo
O Claude descreve um gomo, uma asa ou uma perna uma vez, diz a quem a peça está presa, e a ferramenta calcula o resto. As
ligações vão no `.bbmodel`, prontas para animar.

## Escopo
- `parent`: a peça acompanha o giro de outra.
- `at`: a posição da junta medida a partir da peça de cima (ou da ponta de uma corrente).
- `repeat`: cópias em corrente (cauda, pescoço, tentáculo) ou lado a lado (espinhos, pernas, anel).
- `mirror_as`: uma cópia espelhada, com outro nome.
- `texture_from` e `same_texture`: peças que mostram a mesma textura.
- Uma camada pinta todas as cópias pelo nome da peça original.

## Fora de escopo
- Modelos prontos de cauda, asa ou monstro. A ferramenta só repete e liga o que o Claude escreveu.
- Animação (é do anima3d).

## Interface
```python
class Repeat(DomainModel):
    count: int                      # 2 a 32, contando a primeira
    step: Vec3 = (0, 0, 0)          # de uma junta à próxima, com tudo reto
    rotation: Vec3 = (0, 0, 0)      # giro de cada cópia em relação à anterior
    end_scale: float = 1.0          # tamanho da última cópia; as do meio vão mudando
    linked: bool = True             # corrente; False: todas presas à mesma peça
    same_texture: bool = False      # todas mostram a textura da primeira

class PartSpec(DomainModel):        # campos novos
    parent: str | None = None
    at: Vec3 | None = None          # no lugar de pivot; as caixas também são medidas da junta
    repeat: Repeat | None = None
    mirror_as: str | None = None
    texture_from: str | None = None
    copy_of: str | None = None      # preenchido pela ferramenta

def expand_parts(model: ModelSpec) -> ModelSpec: ...   # cópias escritas uma a uma
def posed(model: ModelSpec) -> ModelSpec: ...          # sem ligações, cada peça onde ela fica
```
```jsonc
// cauda de 8 gomos que afina e sobe, com uma barbatana na ponta
{"name": "tail", "parent": "body", "at": [0, 0, 8], "cubes": [{"origin": [-4, -4, 0], "size": [8, 8, 7]}],
 "repeat": {"count": 8, "step": [0, 0, 6], "rotation": [4, 0, 0], "end_scale": 0.3}},
{"name": "fluke", "parent": "tail", "at": [0, 0, 0], "cubes": [{"origin": [0, -8, 0], "size": [0, 16, 10]}]}
```

## Regras e comportamento
- `pivot` e caixas são escritos com o modelo todo reto, como no Blockbench. O giro de uma peça leva junto as presas a ela.
- Com `at`, a junta fica a essa distância da junta de `parent`, e as caixas são medidas a partir dela.
- Cópias se chamam `tail_1`, `tail_2`, … Prender em `tail`: numa corrente é a **ponta** da última cópia; numa repetição lado a
  lado (`linked: false`), cada cópia ganha a sua (`foot_1`, `foot_2`), e nesse caso `at` é obrigatório. Prender em `tail_3` é só
  naquela.
- `linked: false` gira a partir do giro da própria peça: passo 0 e giro `[0, 45, 0]` com 8 cópias fazem um anel.
- `end_scale` muda caixas e, na corrente, o passo. Lados e passos inteiros continuam inteiros; lado 0 continua 0.
- `mirror_as` espelha em x = 0 a peça e as cópias, com a mesma textura virada. Uma peça presa a outra que tem espelho fica presa
  ao espelho dela.
- `same_texture` pede `end_scale` 1. `texture_from` pede caixas dos mesmos tamanhos.
- Erros que dizem o que mudar: peça de cima que não existe, ligação em círculo, `at` sem `parent`, `at` e `pivot` juntos, nome de
  cópia já usado, espelho de caixa com `faces`.
- O limite de 256 caixas vale para as escritas; com as cópias, 1024.
- A spec salva traz as cópias já escritas; abrir e gerar de novo dá os mesmos bytes.
- No `.bbmodel`, os grupos ficam um dentro do outro. Prévia, medidas e modelo de item usam a posição final.

## Critérios de aceite
- [x] CA1 Uma peça presa a outra girada fica no mesmo lugar que a conta feita à mão, em 3 níveis.
- [x] CA2 Uma corrente reta não tem vão nem sobra entre os gomos, com e sem `end_scale`.
- [x] CA3 `linked: false` faz fila e anel; o que está preso à repetição ganha uma cópia por peça.
- [x] CA4 O espelho de um modelo girado tem os cantos exatamente em −x, e a prévia de frente é simétrica.
- [x] CA5 Pintar `tail` pinta todas as cópias; pintar `tail_2`, só ela.
- [x] CA6 O `.bbmodel` tem os grupos aninhados, e importado de volta dá os mesmos cantos.
- [x] CA7 Os erros da lista acima dizem o que mudar.
- [x] CA8 Modelos sem os campos novos geram os mesmos bytes de antes; a spec salva gera de novo os mesmos bytes.

## Testes
Unit em `core/model/link.py`; integração pelo serviço; goldens existentes sem mudança.

## Notas
- Decisão: as cópias são escritas antes de colocar as caixas no atlas, então todo o resto da ferramenta vê peças comuns.
