# SPEC-032 — Imagens do Chat

- **Status:** Todo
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
- Se não houver, lista as imagens recentes das pastas Downloads, Imagens e Área de trabalho, para o caso de imagem arrastada.
- A resposta mostra a imagem, para o Claude conferir se é a mesma da conversa.

## Fora de escopo
- Ler a conversa ou os arquivos internos do aplicativo.
- Vigiar a área de transferência.

## Interface
```python
class TextureService:
    def chat_image(self, name: str = "chat_image") -> ChatImage: ...    # path, width, height | recent

# infra/clipboard.py
def read_clipboard_image() -> RGBAImage | None: ...
```

## Regras e comportamento
- **Privacidade**: a área de transferência só é lida quando a tool é chamada, e só se o conteúdo for imagem ou um arquivo
  de imagem copiado. Texto nunca é lido.
- Da lista de recentes saem só nome, data e tamanho; o conteúdo de um arquivo só é lido quando o Claude o abre pelo
  caminho. São no máximo 8, das últimas 24 horas, só na raiz de cada pasta.
- Linux: `wl-paste` no Wayland e `xclip` no X11. O aplicativo não passa as variáveis da tela ao servidor, então ele procura
  o endereço da sessão em `/run/user/<uid>`. Windows e macOS: Pillow.
- Sem programa para ler a área de transferência: erro com o comando de instalação.
- Os mesmos limites de qualquer referência: 20 MB e 4096 pixels.
- `TEXGEN_ALLOWED_DIRS` continua valendo para abrir arquivos; se a pasta dos recentes não está liberada, a lista diz isso.
- As instruções mandam chamar esta tool assim que o usuário cola uma imagem, e conferir a imagem devolvida.

## Critérios de aceite
- [ ] CA1 Com uma imagem copiada, a tool devolve o arquivo salvo e a imagem, igual pixel a pixel.
- [ ] CA2 Com um arquivo de imagem copiado no gerenciador de arquivos, devolve esse arquivo.
- [ ] CA3 Com texto copiado, nada é lido, e vêm as imagens recentes.
- [ ] CA4 Sem as variáveis da tela no ambiente, a leitura funciona no Wayland.
- [ ] CA5 Sem `wl-paste` nem `xclip`, o erro diz o que instalar.
- [ ] CA6 O caminho devolvido funciona em `import_pixel_art`, `analyze_reference` e `convert_image`.

## Testes
Unit com um executor de comandos falso; integração do serviço e do MCP; teste manual na área de transferência real.

## Notas
- Descartado: receber a imagem como texto (base64) escrito pelo Claude. Ele vê a imagem, mas não tem os bytes dela.
