# SPEC-023 — Faixas calculadas e comparação com o jogo

- **Status:** Review
- **Fase:** 3
- **Depende de:** SPEC-022
- **Pacotes afetados:** `src/texture_gen/domain/` (`compose.py`, `spec.py`), `src/texture_gen/core/` (`compose/`, `preview/`),
  `src/texture_gen/pipeline/`, `src/texture_gen/application/drawing_guide.md`, `src/texture_gen/adapters/mcp/server.py`

## Contexto
Na revisão da SPEC-022 com o usuário (CA12), a espadona a partir de uma foto só ficou boa depois de duas coisas feitas
**fora** da ferramenta: um script que calculava as faixas da lâmina (fio, chanfro, painel) ao longo da diagonal, e uma
imagem com o resultado ao lado da espada de netherite. Quem usa só o MCP não tem como fazer nenhuma das duas.
O guia também precisa mudar: ele pede um contorno muito escuro em volta de tudo, e as espadas do jogo têm a borda de
cima clara e a de baixo escura.

## Objetivo
O Claude desenha formas compridas e inclinadas (lâmina, cabo, haste, viga) com faixas regulares, compara o resultado com
uma textura do jogo na própria prévia, e o guia ensina o método que funcionou.

## Escopo
- Nova forma `band` em `LayerSpec.shape`: um corte transversal, escrito com caracteres da `legend`, levado ao longo de um eixo.
- Novo `TextureSpec.compare_with`: textura do jogo mostrada ao lado do resultado na prévia.
- `get_drawing_guide` e instruções do MCP: medir a imagem, escolher o tamanho, borda clara e escura, `band`, `compare_with`,
  e um exemplo completo em 32×32.

## Fora de escopo
- Formas prontas ("espada", "machado"): quem decide o desenho é o Claude (SPEC-022). A `band` só repete o corte que ele escreveu.
- Eixos curvos e larguras que variam além da ponta: use a grade.
- Comparação em entidades: a prévia 3D já existe.

## Interface
```python
class Band(DomainModel):
    type: Literal["band"]
    start: PixelPoint              # pixel do eixo onde começa
    end: PixelPoint                # pixel do eixo onde termina (a ponta)
    sections: tuple[str, ...]      # >= 1 cortes, todos com o mesmo número de caracteres
    tip: float = 0                 # comprimento da ponta em `end`; 0 = reta

class TextureSpec(DomainModel):
    compare_with: str | None = None   # 'item/netherite_sword', 'block/obsidian'
```

## Regras e comportamento
**Faixa**
- O corte é lido como uma **coluna** da imagem, de cima para baixo, um caractere por pixel. Se o eixo é mais vertical que
  horizontal, como uma **linha**, da esquerda para a direita. O primeiro caractere fica então do lado da luz.
- O caractere do meio fica no eixo; com número par de caracteres, os dois do meio o dividem (o segundo fica no eixo).
- `sections` com vários cortes: um por pixel de avanço no lado mais longo do eixo, a partir de `start`, em ciclo.
- `tip`: nos últimos `tip` pixels de avanço a faixa afina até o eixo, e os caracteres das bordas acompanham o contorno
  (chanfro). Os do meio somem primeiro.
- `.` não pinta. Vale na legenda, em `mirror`, `erase`, `part`/`face` e nos `auto` de `post` tudo o que vale para `grid`.
- O que passa da tela é recortado (uma lâmina pode terminar no canto). Sem nenhum pixel visível: erro.
- `start` igual a `end`: erro.

**Comparação**
- Acrescenta uma linha à prévia: resultado e textura do jogo com a mesma altura na tela, e os dois de novo em tamanho de
  inventário. Em bloco, usa a face principal, repetida 2×2.
- Não altera a textura nem as métricas. Usa a versão do Minecraft da spec (`compose.version` ou `vanilla.version`) ou a
  mais nova instalada.
- Sem o jogo instalado, ou com textura inexistente: erro, como em `vanilla`. Em entidade: erro.

## Critérios de aceite
- [x] CA1 `band` horizontal, vertical e a 45° pinta o corte certo em cada coluna ou linha, nos dois sentidos do eixo.
- [x] CA2 Com `tip`, a largura só diminui até a ponta e as bordas da ponta usam os primeiros e os últimos caracteres.
- [x] CA3 `sections` cicla ao longo do eixo; larguras diferentes, caractere fora da legenda e eixo de um ponto dão erro claro.
- [x] CA4 `band` funciona com `mirror`, `erase` e em face de mob, e desliga os retoques automáticos como a grade.
- [x] CA5 `compare_with` acrescenta a comparação em item e bloco, sobrevive ao `patch_texture` e não muda os bytes da textura.
- [x] CA6 Os exemplos novos do guia e das instruções validam e geram sem erros.
- [x] CA7 A espadona da revisão, refeita só com a spec (`band` + `grid`), tem a mesma qualidade (revisão visual).

## Testes
Unit (domínio, rasterização, prévia), propriedade (toda cor sai da legenda; simetria do corte), integração e golden da espadona.

## Notas
- Decisão: uma forma genérica, e não "espada" ou "lâmina" prontas. Todas as cores e o corte continuam vindo do Claude.
- Decisão: medir em pixels da coluna, e não em distância. A 45°, 13 caracteres dão 13 pixels em cada coluna, que é como o
  Claude conta ao escrever uma grade.
- **Implementação** (2026-12-29): a espadona aprovada pelo usuário virou o exemplo 32×32 do guia e um golden, refeita com três
  `band` e uma `grid`. Revisada com `compare_with: item/netherite_sword` no Minecraft 26.4.1.
- Falta ver se uma sessão nova do Claude, só com o MCP, chega sozinha a um resultado parecido (vale para o CA12 da SPEC-022).
