# SPEC-036 — Versão do Minecraft

- **Status:** Review
- **Fase:** 4
- **Depende de:** SPEC-010, SPEC-016, SPEC-031
- **Pacotes afetados:** `src/texture_gen/domain/` (`target.py`, `spec.py`), `src/texture_gen/core/model/` (`angles.py`, `item_json.py`),
  `src/texture_gen/infra/` (`vanilla.py`, `exporter/kinds.py`), `src/texture_gen/adapters/mcp/server.py`

## Contexto
A ferramenta escreve os arquivos no formato do 26.4.1 e lê as texturas da versão mais nova instalada. Um mod de 1.20.1 precisa
de outros arquivos: não existe `items/`, e a caixa de um modelo só gira em cinco ângulos. Hoje um item 3D exportado para o 1.20.1
não aparece, ou o jogo recusa o modelo.

## Objetivo
O usuário diz uma vez para qual Minecraft é o mod. Texturas de referência, prévia e arquivos passam a valer para ele.

## Escopo
- `GameTarget`: versão e carregador de mods (`forge`, `neoforge`, `fabric`).
- Padrão do servidor por ambiente: `TEXGEN_MINECRAFT_VERSION` e `TEXGEN_MOD_LOADER`. A spec pode trocar, por textura.
- Tabela do que muda entre versões, num lugar só. As SPECs 037 a 041 consultam essa tabela.
- Export de itens planos e 3D para o 1.20.1.
- `get_spec_schema` e as instruções do MCP dizem qual é o alvo em uso.

## Fora de escopo
- Versões antes da 1.20.1.
- Converter um mod de uma versão para outra.
- Código Java, receitas, loot e tags.

## Interface
```python
class GameTarget(DomainModel):
    version: str | None = None        # "1.20.1"; null: o padrão do servidor, senão a mais nova instalada
    loader: Literal["forge", "neoforge", "fabric"] | None = None

@dataclass(frozen=True)
class GameRules:                      # domain/target.py, sem ler arquivo
    item_definitions: bool            # items/<name>.json (1.21.4)
    free_rotation: bool               # caixas em qualquer ângulo e em mais de um eixo (1.21.11)
    shelf: bool                       # pose na estante, on_shelf (1.21.9)
    gui_sprites: bool                 # textures/gui/sprites com .mcmeta (1.20.2)
    equipment: str | None             # pasta da armadura vestida por arquivo (1.21.2; mudou de lugar na 1.21.4)
    old_forge: bool                   # o NeoForge ainda usa os nomes forge: (1.20.1)

def rules_for(version: str | None) -> GameRules: ...   # null: a mais nova
```
`TextureSpec.target: GameTarget`. `ExportSpec.item_definitions` passa a `bool | None`: null segue a versão.

## Regras e comportamento

| | 1.20.1 | 26.4.1 |
|---|---|---|
| `items/<name>.json` | não existe | obrigatório |
| Rotação de uma caixa | um eixo; −45, −22,5, 0, 22,5 ou 45 | livre |
| Interface | folha com várias peças | uma imagem por peça, com `.mcmeta` |
| Ícone plano e modelo 3D no mesmo item | `forge:separate_transforms`, no Forge | `items/<name>.json` |

- Versão entre as duas: cada linha tem a versão em que mudou (está em `GameRules`). Versão antes da 1.20.1: erro.
- As texturas vanilla (`mode='vanilla'`, `compare_with`, `sprite`, `vanilla:`) vêm da versão do alvo. Se ela não está instalada,
  o erro diz como baixar. Nunca se usa outra versão em silêncio.
- **Rotação no 1.20.1:** um quarto de volta sai de graça: a caixa é escrita já virada, com a textura de cada face virada junto. O que
  sobra do giro vai para o ângulo permitido mais próximo, entre todos os eixos. As partes continuam presas às suas mães. A prévia mostra o
  modelo **já ajustado**, e um aviso lista as partes com o ângulo pedido e o usado. Diferença acima de 11,25°, ou giro em mais de
  um eixo: o aviso sugere dividir a parte em caixas retas ou usar o GeckoLib (anima3d, SPEC-009).
- O ajuste só vale para item e bloco. Mobs são código ou GeckoLib e giram livremente.
- **Item 3D com ícone no Forge 1.20.1:** `models/item/<name>.json` usa `forge:separate_transforms`, com o modelo 3D na base e o
  desenho plano em `gui`, `ground` e `fixed`. Os dois modelos ficam em arquivos ao lado.
- No Fabric 1.20.1 não há esse carregador: o item sai em 3D em todo lugar, e uma nota diz o que falta no código.
- Lugares que só existem em versões novas (`on_shelf`) não são escritos nas antigas.
- Sem alvo definido em lugar nenhum, tudo continua como hoje.

## Critérios de aceite
- [x] CA1 Com o alvo 1.20.1, item, bloco e item 3D não geram `items/` nem campos que o jogo não lê.
- [x] CA2 Todo elemento escrito para o 1.20.1 tem um eixo e um dos cinco ângulos (propriedade).
- [x] CA3 A prévia e o arquivo usam os mesmos ângulos ajustados, e o aviso cita parte, ângulo pedido e usado.
- [x] CA4 Item com ícone no Forge 1.20.1 tem a estrutura que o carregador do Forge lê, com os três lugares planos.
- [x] CA5 A textura vanilla vem da versão do alvo; sem ela instalada, erro que cita a versão.
- [x] CA6 Spec sem alvo dá os mesmos bytes de antes (goldens).
- [x] CA7 O ambiente define o padrão, e a spec vence o ambiente.
- [ ] CA8 (manual) Espada plana, clava 3D com ícone e minério aparecem certos num mod Forge 1.20.1.

## Testes
Unit da tabela, propriedade dos ângulos, integração do export em `tmp_path` e leitura do jar 1.20.1 (pulado sem ele).

## Notas
- Conferido em 2026-12-30 no jar do 1.20.1 e no Forge 47.4.32: a mensagem dos cinco ângulos está no jogo; não há `items/`;
  `SeparateTransformsModel` lê `base` e `perspectives`. O pacote de recursos é o 15.
- As versões do meio vêm do histórico da Minecraft Wiki (2026-12-30), menos a 1.20.2 dos sprites de interface, que a wiki não data
  numa página só. Entre a 1.21.6 e a 1.21.10 o jogo já aceita outros ângulos num eixo; os cinco continuam válidos ali.
- O 1.20.1 já instalado pelo CurseForge serve: basta apontar `TEXGEN_MINECRAFT_DIR` para a pasta `Install`.
