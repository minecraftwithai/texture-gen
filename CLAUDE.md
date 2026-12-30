# CLAUDE.md — texture-gen

Gerador de texturas Minecraft em Python, operado pelo Claude. Arquitetura em `PLAN.md`; escopo em `specs/`.

## Como trabalhar neste repo
- O trabalho é feito **por SPEC** (`specs/SPEC-XXX-*.md`). Implemente apenas o escopo da SPEC pedida.
- Se a implementação precisar divergir da SPEC, **pare e proponha a mudança na SPEC** antes de codar.
- TDD: escreva primeiro os testes dos critérios de aceite, depois implemente.
- Ao terminar: rode os comandos de verificação abaixo e atualize o status em `specs/README.md` e na SPEC.
- Use o **Context7** para confirmar APIs de bibliotecas (principalmente `mcp` v2, `typer`, `pydantic`, `uv_build`) em vez de confiar na memória.

## Comandos
- Instalar: `uv sync --all-groups`
- Testes: `uv run pytest` (perf: `uv run pytest -m perf`)
- Lint/format: `uv run ruff check . --fix` e `uv run ruff format .`
- Tipos: `uv run mypy src`
- Atualizar goldens (só após revisar visualmente): `uv run pytest --update-golden`
- Nunca use `pip` diretamente. Dependências entram com `uv add` / `uv add --group dev`.

## Arquitetura (regras obrigatórias)
- Camadas: `domain` ← `core` ← `pipeline` ← `application` ← `adapters`; `infra` é usada por `application`.
- `core/` é **puro**: sem I/O, sem estado global, sem `print`. Entrada e saída são `RGBAImage` (`NDArray[np.uint8]`, shape `(H, W, 4)`).
- Adapters (`cli`, `mcp`) chamam **somente** `application.TextureService`. Nenhuma regra de negócio neles.
- `tests/test_architecture.py` protege essas regras. Não o desabilite.
- Aleatoriedade só via `np.random.Generator` derivado de `spec.seed`. Determinismo é requisito (mesma spec = mesmos bytes).
- Cor: cálculos em OKLab. Nunca gere preto ou branco puro em ramps/contornos, salvo pedido explícito.
- Quem desenha é o Claude, na spec (`compose`, SPEC-022). Não crie geradores procedurais de texturas.
- Novos downscalers, removedores de fundo e regras de validação entram pelo **registry** (decorator), sem alterar código existente.

## Estilo de código
- Python 3.15, `mypy --strict`, Ruff (100 colunas).
- Código e identificadores em inglês. Docs e SPECs em português.
- Docstrings estilo Google nas APIs públicas.
- `pathlib.Path` para caminhos. Exceções próprias de `texture_gen.errors`, com mensagens acionáveis.
- Modelos Pydantic `frozen=True, extra="forbid"`.
- Funções pequenas. Prefira funções puras a classes quando não houver estado.

## Testes
- Espelhe `src/` em `tests/unit/`. Integração em `tests/integration/`.
- Fixtures de imagem geradas por código (pequenas). Não adicione imagens grandes ao repo.
- Use Hypothesis para invariantes (tamanho de saída, cores dentro da paleta, alfa binário).
- Goldens em `tests/golden/`: só atualize depois de olhar a prévia e confirmar que melhorou.

## Commits
- Conventional Commits, citando a SPEC: `feat(core): add edge-aware downscaler (SPEC-004)`.
- Uma branch por SPEC: `spec/004-downscale`.
