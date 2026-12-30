# SPEC-032 — Imagens do Chat

- **Status:** Review
- **Fase:** 5
- **Depende de:** SPEC-013, SPEC-025
- **Pacotes afetados:** `src/texture_gen/infra/clipboard.py`, `src/texture_gen/application/service.py`,
  `src/texture_gen/adapters/mcp/server.py`

## Contexto
O uso principal é pelo Chat do Claude. O Chat não entrega às ferramentas a imagem colada na conversa: elas só leem arquivos
do computador. Hoje o usuário precisa salvar a imagem e escrever o caminho dela.

## Objetivo
O usuário cola a imagem no Chat e a ferramenta a encontra, sem salvar nada nem escrever caminho.

## Escopo
- Tool `get_chat_image`: pega a imagem que ainda está na área de transferência (quem cola, copiou antes) e a guarda em
  `<workdir>/_images/`.
- Se não houver, lista as imagens recentes das pastas Downloads, Imagens (e Capturas de tela) e Área de trabalho, para o caso
  de imagem arrastada.
- A resposta mostra a imagem, para o Claude conferir se é a mesma da conversa.

## Fora de escopo
- Ler a conversa ou os arquivos internos do aplicativo.
- Vigiar a área de transferência.

## Interface
```python
class TextureService:
    def chat_image(self) -> ChatImage: ...    # path, width, height | recent, notes

# infra/clipboard.py
class Clipboard:
    def read(self) -> Copied | None: ...            # os bytes de uma imagem ou um arquivo de imagem
```

## Regras e comportamento
- **Privacidade**: a área de transferência só é lida quando a tool é chamada, e só se o conteúdo for imagem ou um arquivo
  de imagem copiado. Texto nunca é lido.
- Da lista de recentes saem só nome, data e tamanho; o conteúdo de um arquivo só é lido quando o Claude o abre pelo
  caminho. São no máximo 8, das últimas 24 horas, só na raiz de cada pasta.
- Linux: `wl-paste` no Wayland e `xclip` no X11. O aplicativo não passa as variáveis da tela ao servidor, então ele procura
  o endereço da sessão em `/run/user/<uid>`. Windows e macOS: Pillow.
- Sem programa para ler a área de transferência: a resposta traz o comando de instalação e as imagens recentes.
- O nome do arquivo guardado vem do conteúdo: a mesma imagem não é guardada duas vezes, e uma nova não apaga a anterior.
- Os mesmos limites de qualquer referência: 20 MB e 4096 pixels.
- `TEXGEN_ALLOWED_DIRS` continua valendo para abrir arquivos; se a pasta dos recentes não está liberada, a lista diz isso.
- As instruções mandam chamar esta tool assim que o usuário cola uma imagem, e conferir a imagem devolvida.

## Critérios de aceite
- [x] CA1 Com uma imagem copiada, a tool devolve o arquivo salvo e a imagem, igual pixel a pixel.
- [x] CA2 Com um arquivo de imagem copiado no gerenciador de arquivos, devolve esse arquivo.
- [x] CA3 Com texto copiado, nada é lido, e vêm as imagens recentes.
- [x] CA4 Sem as variáveis da tela no ambiente, a leitura funciona no Wayland.
- [x] CA5 Sem `wl-paste` nem `xclip`, a resposta diz o que instalar.
- [x] CA6 O caminho devolvido funciona em `import_pixel_art`, `analyze_reference` e `convert_image`.

## Testes
Unit com um executor de comandos falso; integração do serviço e do MCP; teste manual na área de transferência real.

## Notas
- Descartado: receber a imagem como texto (base64) escrito pelo Claude. Ele vê a imagem, mas não tem os bytes dela.
- 2026-12-30: conferido na área de transferência real do usuário, só com as variáveis que o aplicativo passa: achou a sessão, viu
  que havia texto e não o leu. Falta o usuário colar uma imagem de verdade no Chat.
