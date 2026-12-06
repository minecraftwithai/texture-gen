# SPEC-003 — I/O de imagem e pré-processamento

- **Status:** Todo
- **Fase:** 1
- **Depende de:** SPEC-001
- **Pacotes afetados:** `src/texture_gen/infra/image_io.py`, `src/texture_gen/core/preprocess/`

## Contexto
A referência vem de outra IA: geralmente quadrada, grande, com fundo liso (às vezes não tão liso), objeto centralizado e
margem sobrando. Antes de reduzir, é preciso isolar o objeto.

## Objetivo
Carregar a imagem com segurança, remover o fundo, recortar o objeto e normalizá-lo num quadrado.

## Escopo
- `infra/image_io.py`:
  - `load_image(path) -> RGBAImage` (PNG/JPG/WebP; converte para RGBA; aplica a orientação EXIF; limite de 4096×4096 e de 20 MB).
  - `save_png(img, path)` (RGBA 8 bits, sem perfil ICC nem metadados, `optimize=True`).
- `core/preprocess/background.py` (**Strategy**):
  - `BackgroundRemover` Protocol: `__call__(img) -> RGBAImage`.
  - `NoopRemover`, `AlphaRemover` (usa o alfa existente), `BorderFloodRemover` (amostra a cor da borda e faz flood-fill em OKLab com tolerância `tol`).
  - `auto`: usa o alfa se a imagem já tiver transparência significativa; senão, `BorderFlood`.
  - `RembgRemover` só se o extra `bg` estiver instalado (import tardio, erro claro se não estiver).
- `core/preprocess/crop.py`: `autocrop(img, padding_ratio=0.0) -> RGBAImage` (bounding box do alfa) e `square_pad(img)` (centraliza num quadrado transparente).
- `core/preprocess/normalize.py`: limpeza de franja/halo (pixels semi-transparentes na borda → alfa binário com limiar).

## Fora de escopo
- Correção de perspectiva de cubo (pós-v1).

## Regras e comportamento
- Itens: fundo removido + autocrop + quadrado com margem 0.
- Blocos: **sem** remoção de fundo e **sem** autocrop por padrão (a textura ocupa a imagem toda). Opção `reference.crop = "center"` para recortar um quadrado central.
- Imagem inválida, grande demais ou formato não suportado ⇒ `ReferenceImageError` com mensagem acionável.

## Critérios de aceite
- [ ] CA1 Um PNG com fundo branco liso e um círculo vermelho resulta em alfa 0 fora do círculo (±1 px de tolerância na borda).
- [ ] CA2 `autocrop` de um objeto 100×40 num canvas 512×512 retorna 100×40, e `square_pad` retorna 100×100 centralizado.
- [ ] CA3 JPG sem alfa é carregado como RGBA com alfa 255.
- [ ] CA4 Arquivo inexistente ou corrompido gera `ReferenceImageError`.
- [ ] CA5 `save_png` → `load_image` preserva os pixels exatamente.
- [ ] CA6 Sem o extra `bg`, pedir `background="rembg"` gera um erro explicando como instalar.

## Testes
Fixtures geradas por código em `tests/fixtures/` (imagens pequenas e sintéticas, sem arquivos grandes no repo).
