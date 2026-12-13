# SPEC-000 — Bootstrap do projeto

- **Status:** Done (desenvolvimento no WSL; ver Notas)
- **Fase:** 0
- **Depende de:** —
- **Pacotes afetados:** raiz do repo, `src/texture_gen/`, `tests/`

## Contexto
Antes de qualquer lógica, o projeto precisa de ambiente reprodutível, qualidade automatizada e o esqueleto das camadas.

## Objetivo
Repositório instalável com `uv sync`, com as ferramentas de qualidade configuradas, os pacotes vazios de cada camada e um teste que protege a regra de dependência entre camadas.

## Escopo
- `git init`, `.gitignore` (Python, uv, `.venv`, `site/`, `out/`, caches).
- `.python-version` = `3.15`.
- `pyproject.toml` com:
  - `[project]` nome `texture-gen`, `requires-python = ">=3.15"`, deps de runtime: `pillow`, `numpy`, `scipy`, `pydantic`, `typer`, `mcp`.
  - `[project.optional-dependencies]` `bg = ["rembg"]` (documentar que ainda não instala em 3.15).
  - `[dependency-groups]` `dev` (pytest, pytest-cov, hypothesis, ruff, mypy, pre-commit) e `docs` (mkdocs, mkdocs-material, mkdocstrings-python).
  - `[project.scripts]` `texgen = "texture_gen.adapters.cli.app:main"` e `texgen-mcp = "texture_gen.adapters.mcp.server:main"` (stubs por enquanto).
  - Build backend: `uv_build` (confirmar no Context7) ou `hatchling`.
  - Config de `ruff`, `mypy` (strict, plugin pydantic) e `pytest` (`--strict-markers`, cobertura).
- Esqueleto de pacotes conforme PLAN §4, cada um com `__init__.py` e docstring do módulo explicando a responsabilidade da camada.
- `src/texture_gen/errors.py` com a hierarquia base: `TextureGenError` → `SpecError`, `ReferenceImageError`, `GenerationError`, `ExportError`.
- `.pre-commit-config.yaml` (ruff, ruff-format, mypy, end-of-file-fixer, check-added-large-files).
- `tests/test_architecture.py`.
- Confirmar versões e APIs com o **Context7** e gerar o `uv.lock`.

## Fora de escopo
- Qualquer lógica de imagem.
- CI remoto (pode virar SPEC futura).

## Interface
`tests/test_architecture.py` percorre `src/texture_gen/**.py` com `ast` e verifica:

| Camada | Pode importar |
|---|---|
| `domain` | stdlib, pydantic, numpy (só tipos) |
| `core` | `domain`, numpy, scipy, PIL |
| `pipeline` | `core`, `domain`, numpy (desde a SPEC-011) |
| `application` | `pipeline`, `core`, `domain`, `infra` |
| `infra` | `domain`, PIL, stdlib |
| `adapters.*` | `application`, `domain`, `errors` (**não** importa `core` nem `pipeline`) |

Esclarecimentos da implementação:
- A stdlib é sempre permitida. `errors` pode ser importado por qualquer camada e importa só a stdlib.
- `__init__.py` raiz importa só a stdlib. Nenhuma camada importa o pacote raiz `texture_gen`.
- Terceiros: `domain`, `core`, `pipeline` e `infra` só podem importar os listados acima. `application` e `adapters` (typer, mcp) podem importar qualquer terceiro.
- Um pacote novo em `texture_gen/` sem regra na tabela é violação. Para criá-lo, atualize a SPEC e o `RULES` do teste.
- Imports dentro de `if TYPE_CHECKING:` também são verificados.

## Critérios de aceite
- [x] CA1 `uv sync --all-groups` funciona do zero no ambiente de desenvolvimento (WSL/Ubuntu; também passou no Windows).
- [x] CA2 `uv run pytest` passa (teste de arquitetura + smoke de import de `texture_gen.__version__`). *35/35 no WSL.*
- [x] CA3 `uv run ruff check .`, `uv run ruff format --check .` e `uv run mypy src` limpos.
- [x] CA4 `uv run texgen --help` e `uv run texgen-mcp --help` executam (stubs).
- [x] CA5 O teste de arquitetura **falha** quando um import proibido é inserido (testado com um módulo fake em `tmp_path`).
- [x] CA6 `pre-commit run --all-files` passa.

## Testes
- `test_architecture.py` (com caso positivo e negativo).
- `test_smoke.py`.

## Notas
Python 3.15 escolhido por ser a versão mais recente com wheels de todas as deps de runtime. `rembg` fica como extra até o `onnxruntime` publicar wheel cp315.

Decisões da implementação (2026-12-06):
- Versões confirmadas no Context7 (CLI `ctx7`): `uv_build>=0.13.13,<0.14`. No `mcp` 2.x, o `FastMCP` virou `from mcp.server import MCPServer`. O lock bate com a tabela do PLAN §2.
- O extra `bg` (`rembg`) entra no lock, mas não instala em 3.15: o `scikit-image` também não tem wheel cp315 e o sdist exige compilador C.
- O stub `texgen-mcp` sobe um `MCPServer` sem tools via stdio. O stub `texgen` tem só `--help` e `--version` (o README cita `--version`).
- Ruff: regras do PLAN §5.1 + `D` (Google). `*.md` excluído, porque o Ruff 0.17 formataria os blocos de código das SPECs. Em `tests/`, `D` e `PLR2004` são ignorados.
- O pre-commit usa hooks `local` com `uv run`, para ruff/mypy saírem do `uv.lock`.
- `.gitattributes` fixa LF.

**Decisão: desenvolvimento no WSL (2026-12-06).** No Windows 11, o Smart App Control (SAC) em modo *enforce* bloqueia executáveis e DLLs sem reputação: os launchers `.exe` do `.venv\Scripts`, a extensão Rust do `cryptography` (dependência do `mcp`) e os módulos mypyc do `mypy`. Por isso o projeto passa a ser desenvolvido no WSL 2 (Ubuntu):
- O repositório fica no sistema de arquivos do Linux (`~/projects/texture-gen`), não em `/mnt/c`, que é lento.
- O uv é instalado no Ubuntu (instalador oficial) e cria o `.venv` Linux. O `uv.lock` não mudou.
- Todos os critérios (CA1–CA6) passam no WSL: pytest 35/35, ruff e mypy limpos, `texgen --help` e `texgen-mcp --help` executam, pre-commit passa.
- O Claude Desktop (Windows) sobe o MCP server pelo `wsl.exe` (ver README).
