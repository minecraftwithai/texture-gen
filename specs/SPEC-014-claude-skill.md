# SPEC-014 — Skill do Claude

- **Status:** Todo
- **Fase:** 5
- **Depende de:** SPEC-012 (CLI). Referencia a SPEC-013.
- **Pacotes afetados:** `skill/`

## Contexto
A ferramenta é só metade do resultado. A outra metade é o Claude saber **como** usá-la: escolher o modo, escrever boas specs,
julgar a prévia e iterar. A skill (e as instructions do MCP) carregam esse conhecimento.

## Objetivo
Uma skill instalável (`skill/SKILL.md` + referências) que leva o Claude a gerar texturas de qualidade com poucas iterações.

## Escopo
- `skill/SKILL.md` (frontmatter `name: texture-gen`, `description` com os gatilhos: "textura minecraft", "minecraft texture", "bloco", "item 16x16", "converter imagem em textura"):
  1. Decidir o modo: coisa nova → `compose`, desenhada em grade (com a imagem do usuário como guia, se houver); variante de algo do jogo → `vanilla`; converter uma imagem pronta → `reference`.
  2. Se não houver imagem e o pedido for complexo, **sugerir ao usuário um prompt para a IA geradora** (fundo branco liso, objeto centralizado, vista frontal/lateral, estilo pixel art, sem sombra projetada).
  3. Ler o guia de desenho (`texgen guide`) e consultar `texgen schema` quando estiver em dúvida.
  4. Escrever a spec, rodar `generate`, **abrir a folha de prévia** e o report.
  5. Avaliar com o checklist (abaixo). Corrigir via spec ou `patch`. Repetir enquanto houver algo a corrigir e mostrar ao usuário.
  6. Exportar quando o usuário aprovar.
- `skill/reference/style-guide.md`: regras de estilo Minecraft (luz no canto superior esquerdo, 3–5 tons por material, hue shift, contorno `darken_base`, sem preto puro, legibilidade da silhueta, densidade de detalhe em 16×16).
- `skill/reference/review-checklist.md`: silhueta legível? paleta coerente? contraste? pixels soltos? emenda (blocos)? parece vanilla ao lado de blocos/itens vizinhos?
- `skill/reference/spec-examples/`: de 6 a 10 specs comentadas (bloco, bloco com faces, minério sobre pedra vanilla, espada e mob em grade, item por referência).
- `skill/reference/prompt-templates.md`: prompts prontos para gerar referências em outra IA, por tipo (item, bloco).
- Instruções de instalação da skill no Claude Code (cópia/link para `~/.claude/skills/texture-gen`) no README.

## Fora de escopo
- Publicação em marketplace de plugins (pode virar SPEC futura empacotando skill + MCP como plugin).

## Critérios de aceite
- [ ] CA1 `SKILL.md` com menos de ~400 linhas; detalhes ficam em `reference/` (carregados sob demanda).
- [ ] CA2 Todas as specs de exemplo validam (`texgen generate --dry-run` ou teste que valida cada uma).
- [ ] CA3 Teste manual: numa sessão nova do Claude Code com a skill, os pedidos "minério de rubi" e "espada de obsidiana" produzem texturas aceitáveis em ≤ 3 iterações (registrar o resultado no PR).
- [ ] CA4 As instructions do MCP (SPEC-013) e a skill não se contradizem (mesmo fluxo e mesmas regras).

## Testes
Teste automatizado das specs de exemplo + avaliação manual documentada.
