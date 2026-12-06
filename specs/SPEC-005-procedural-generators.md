# SPEC-005 — Geradores procedurais (blocos)

- **Status:** Todo
- **Fase:** 3
- **Depende de:** SPEC-002
- **Pacotes afetados:** `src/texture_gen/core/generators/`

## Contexto
No modo **descrição**, o Claude não desenha: ele escolhe um gerador e os parâmetros a partir do pedido do usuário
("minério ciano em pedra", "tábua de madeira avermelhada"). Os geradores produzem texturas de bloco no estilo vanilla.

## Objetivo
Um registry de geradores determinísticos, cada um com parâmetros tipados e documentados (o Claude lê esses parâmetros pela tool `list_generators`).

## Escopo
- `registry.py`: decorator `@register_generator(name, params_model)`, `get_generator(name)`, `list_generators() -> list[GeneratorInfo]` (nome, descrição, schema dos parâmetros, exemplo).
- Protocol: `Generator.__call__(size: int, palette: Palette, params: BaseModel, rng: np.random.Generator) -> RGBAImage`.
- `noise.py`: value noise e fBm **tileáveis** (periódicos no tamanho da textura), Worley/cellular simples. Tudo em NumPy.
- Geradores (MVP marcado com ★):
  - ★ `stone`: fBm + manchas, 4 a 5 tons.
  - ★ `ore`: base (`stone`, `deepslate`, `netherrack`, ou outro gerador) + N clusters com formato orgânico, ramp do acento com highlight.
  - `dirt`, `sand`, `gravel`: variações de ruído granulado.
  - `planks`: tábuas horizontais com junções e veios.
  - `log_side` / `log_top`: casca vertical / anéis concêntricos.
  - `bricks`: grade deslocada com argamassa.
  - `metal_block`: placa com bisel e highlight.
  - `leaves`: ruído com transparência parcial (alfa binário).
- Saída já **seamless** (ruído periódico). O pós-processo apenas verifica.

## Fora de escopo
- Itens (SPEC-006), animação.

## Regras e comportamento
- Os geradores usam **somente** cores da paleta recebida (índices do ramp), mapeando valores de ruído para os níveis do ramp.
- A distribuição de tons segue o vanilla: tom médio predominante e extremos raros (definir os pesos por gerador).
- Os parâmetros têm defaults bons, então `{"generator": "stone"}` sozinho já gera um resultado aceitável.

## Critérios de aceite
- [ ] CA1 Cada gerador retorna `(size, size, 4)` para size ∈ {16, 32, 64}.
- [ ] CA2 Determinismo: mesma seed = mesmos bytes; seeds diferentes = imagens diferentes.
- [ ] CA3 Todo gerador produz textura seamless (a métrica de tiling da SPEC-008 ≥ limiar).
- [ ] CA4 Saída 100% dentro da paleta recebida.
- [ ] CA5 `ore` com `clusters=4` gera de 3 a 5 componentes conectados da cor de acento.
- [ ] CA6 `list_generators()` retorna o schema JSON de parâmetros e um exemplo válido para cada gerador.
- [ ] CA7 Golden para `stone` e `ore` em 16×16, **revisado visualmente** pelo dev antes de versionar.

## Testes
Unit + propriedade + golden. A calibração visual é feita com a prévia 3×3 da SPEC-009.
