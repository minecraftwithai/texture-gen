# SPEC-003 — I/O de imagem e pré-processamento

- **Status:** Done
- **Fase:** 1
- **Depende de:** SPEC-001
- **Pacotes afetados:** `src/texture_gen/infra/image_io.py`, `src/texture_gen/infra/rembg_remover.py`,
  `src/texture_gen/core/preprocess/`, `tests/test_architecture.py` (`RULES`: `infra` pode importar `rembg`)

## Contexto
A referência vem de outra IA: geralmente quadrada, grande, com fundo liso (às vezes não tão liso), objeto centralizado e
margem sobrando. Antes de reduzir, é preciso isolar o objeto.

## Objetivo
Carregar a imagem com segurança, remover o fundo, recortar o objeto e normalizá-lo num quadrado.

## Escopo
- `infra/image_io.py`:
  - `load_image(path) -> RGBAImage` (PNG/JPG/WebP; converte para RGBA; aplica a orientação EXIF; limite de 4096×4096 e de 20 MB).
  - `save_png(img, path)` (RGBA 8 bits, sem perfil ICC nem metadados, `optimize=True`).
- `infra/rembg_remover.py`: `RembgRemover`, só se o extra `bg` estiver instalado (import tardio, erro claro se não
  estiver). Fica em `infra` e não em `core` porque o rembg faz I/O (baixa e carrega um modelo) e o `core` é puro.
- `core/preprocess/background.py` (**Strategy**):
  - `BackgroundRemover` Protocol: `__call__(img) -> RGBAImage`.
  - `NoopRemover`, `AlphaRemover` (usa o alfa existente), `BorderFloodRemover` (amostra a cor da borda e faz flood-fill em OKLab com tolerância `tol`).
  - `AutoRemover` (`auto`): usa o alfa se a imagem já tiver transparência significativa; senão, `BorderFlood`.
  - Registry: `register_remover(name)` (decorator) e `get_remover(name, **kwargs)`, com `none`, `alpha`,
    `border_flood` e `auto`. O `rembg` é registrado pela `application` (SPEC-011), a única camada que vê core e infra.
- `core/preprocess/crop.py`: `autocrop(img, padding_ratio=0.0) -> RGBAImage` (bounding box do alfa),
  `square_pad(img)` (centraliza num quadrado transparente) e `center_square(img)` (recorta o quadrado central).
- `core/preprocess/normalize.py`: `clean_fringe(img, threshold=128)`, limpeza de franja/halo (pixels
  semi-transparentes na borda → alfa binário com limiar).
- `core/preprocess/prepare.py`: `prepare_reference(img, reference: ReferenceSpec, kind: TextureKind) -> RGBAImage`,
  que aplica as regras por tipo; o estágio `Preprocess` da SPEC-011 só chama essa função.

## Fora de escopo
- Correção de perspectiva de cubo (pós-v1).
- Ligar o `RembgRemover` ao registry (SPEC-011).

## Regras e comportamento
- Itens: fundo removido + `clean_fringe` + autocrop (margem `reference.padding`) + quadrado (`square_pad`).
- Blocos: **sem** remoção de fundo e **sem** autocrop por padrão (a textura ocupa a imagem toda); `background="auto"`
  em bloco vira `none`. Opção `reference.crop = "center"` para recortar um quadrado central; sem ela, uma imagem não
  quadrada é completada com `square_pad`.
- `auto`: usa o alfa se ≥ 1% dos pixels tiverem alfa < 128; senão, `border_flood`.
- `BorderFloodRemover(tol=0.06)`: cor de fundo = mediana dos pixels da borda em OKLab; o fundo é a região 4-conectada
  à borda com ΔE_OK ≤ `tol` (componentes conexos via `scipy.ndimage.label`). Pixels já transparentes contam como fundo.
- `autocrop` usa alfa ≥ 128; a margem é `round(padding_ratio × max(h, w))` px de cada lado.
- `clean_fringe`: alfa vira 0/255 pelo limiar, e o RGB dos pixels transparentes vira 0.
- `load_image`: arquivo ≤ 20 MB (checado antes de abrir) e cada lado ≤ 4096 px (checado antes de decodificar);
  formatos restritos via `Image.open(..., formats=["PNG", "JPEG", "WEBP"])`.
- `save_png`: cria a pasta de destino; array inválido ⇒ `ValueError`; falha de escrita ⇒ `ExportError`.
- Imagem inválida, grande demais, formato não suportado, sem nenhum pixel visível após a remoção de fundo, ou
  removedor desconhecido/indisponível ⇒ `ReferenceImageError` com mensagem acionável.

## Critérios de aceite
- [x] CA1 Um PNG com fundo branco liso e um círculo vermelho resulta em alfa 0 fora do círculo (±1 px de tolerância na borda).
- [x] CA2 `autocrop` de um objeto 100×40 num canvas 512×512 retorna 100×40, e `square_pad` retorna 100×100 centralizado.
- [x] CA3 JPG sem alfa é carregado como RGBA com alfa 255.
- [x] CA4 Arquivo inexistente ou corrompido gera `ReferenceImageError`.
- [x] CA5 `save_png` → `load_image` preserva os pixels exatamente.
- [x] CA6 Sem o extra `bg`, pedir `background="rembg"` gera um erro explicando como instalar.

## Testes
Fixtures geradas por código em `tests/fixtures/` (imagens pequenas e sintéticas, sem arquivos grandes no repo).

## Notas
- 2026-12-06: lacunas e o conflito com a regra de camadas resolvidos antes da implementação (aprovado pelo dev):
  `RembgRemover` em `infra`, registry de removedores, limiar do `auto`, detalhes do `BorderFlood`, `center_square`,
  `clean_fringe`, `prepare_reference`, limites do `load_image` e erros do `save_png`.
- Na implementação, `RULES` também passou a deixar `infra` importar `numpy`: é consequência direta da interface
  desta SPEC (`load_image -> RGBAImage`, que é um array NumPy), e a regra da SPEC-000 tinha só `PIL`. Para o mypy
  entender o `scipy`, entrou `scipy-stubs` no grupo `dev`.
- Os testes usam fixtures sintéticas em `tests/fixtures/images.py`; o rembg é testado com um módulo falso em
  `sys.modules` (o extra não instala em 3.15).
- APIs do rembg (`new_session`, `remove(img, session=...)`) conferidas no Context7 (`/danielgatis/rembg`).
- APIs do Pillow conferidas no Context7 (`/websites/pillow_readthedocs_io_en_stable`): `Image.open(formats=...)`,
  `ImageOps.exif_transpose`, `Image.fromarray` sem `mode` (o parâmetro foi parcialmente removido na 13.0).
