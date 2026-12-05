# Erros comuns e como resolver

Consulte esta tabela quando uma chamada der erro ou o resultado não bater com o pedido.

## Erros de execução

| Mensagem / sintoma | Causa | Solução |
|---|---|---|
| `ModuleNotFoundError: No module named 'mcp3d'` | O Blender foi reiniciado ou a biblioteca nunca foi carregada | Rode de novo a Etapa 0 (carregar mcp3d) |
| `FileNotFoundError` ao carregar mcp3d | A skill está em outra pasta | Use o caminho "Base directory" que aparece quando a skill é carregada + `/scripts/mcp3d.py` |
| `PermissionError` ao carregar mcp3d (comum no Blender da Microsoft Store) | O Blender não tem permissão de ler a pasta `.claude` | Copie `scripts/mcp3d.py` (com suas ferramentas de arquivo) para a mesma pasta do `.blend` aberto e carregue de lá: `p = os.path.join(os.path.dirname(bpy.data.filepath), "mcp3d.py")` |
| `enum "BLENDER_EEVEE_NEXT" not found` | No Blender 5.x o motor voltou a se chamar `BLENDER_EEVEE` | Use `m.motor_render("EEVEE")`, que escolhe o nome certo sozinho |
| `Warning: Active object is not a selected mesh` / `context is incorrect` / `poll() failed` | Código usou `bpy.ops` que depende de seleção | Use as funções da mcp3d (não dependem de seleção). Para aplicar modificador: `m._aplicar_modificador(obj, mod)` |
| `KeyError: Objeto 'X' não existe` | Nome errado ou peça apagada | A mensagem lista os objetos que existem: use o nome exato |
| `Communication error with Blender` / `Connection closed` | Add-on parou, Blender fechado ou travado num render longo | Peça ao usuário para conferir a aba MCP for Blender (Start MCP Server). Não invente que está "desconectado" sem mostrar o erro |
| Chamada demora muito e volta erro de tempo | Muitos booleans de uma vez ou cilindros com muitos lados | Divida em mais etapas; use `segmentos=32` em peças pequenas |

## Erros de resultado (o código "deu certo", mas a peça está errada)

| Sintoma | Causa provável | Como confirmar | Solução |
|---|---|---|---|
| Peça "sumiu" / só aparece o cubo | Escala: peça em mm, cubo padrão de 2 m | `m.relatorio()` mostra a peça com tamanho em mm | Não é erro. Esconda o Cube só se o usuário pedir ou concordar |
| Peça com tamanho 1000× errado | Passou metros para função que espera mm (ou o contrário) | `m.medidas(obj)` | Na mcp3d tudo é **mm**. `obj.location` direto é em **metros** |
| Peça deitada quando devia estar em pé (ou o contrário) | `eixo` errado, ou rotação usada para "consertar" o formato | `rot=` no relatório diferente de (0,0,0) sem motivo | Refaça com o `eixo` certo. **Não gire para disfarçar** uma peça construída torta |
| Peça em formato de "L" ou partes separadas | Partes criadas em centros errados antes de juntar | Olhe `centro(mm)` de cada parte ANTES do `boolean`/`juntar` | Calcule os centros a partir de um ponto de referência (ex.: o pino) |
| Boolean não cortou nada | Cortador não encosta na peça, ou está dentro sem atravessar | `m.medidas` do cortador antes do boolean | O cortador precisa atravessar a face (0,05–0,1 mm a mais) |
| "Película" fina sobrando no corte | Cortador do tamanho exato da peça | — | Cortador 0,05–0,1 mm maior na direção do corte |
| Malha com buracos / sombreado preto depois do UNION | Duas faces no mesmo plano (ex.: duas peças com a mesma espessura) | — | Deixe uma das peças 0,1–0,2 mm mais fina ou mais grossa |
| Anel "sobrando" para fora do pistão | Diâmetro externo do anel maior que o da peça | `m.conferir("Anel_1", x=86)` | Anel com o mesmo diâmetro da parede e interno maior que o fundo da canaleta |
| Cubo/objetos antigos "voltaram" | O arquivo foi reaberto e carregou a última versão SALVA | O log mostra "opened" | Nunca reabra: `m.ja_esta_aberto(caminho)` antes de abrir |
| Objetos extras (Cylinder, Sphere, Cube.001…) sobrando | Tentativas que falharam no meio | `m.relatorio()` no fim | Apague só os que VOCÊ criou nesta tarefa. Na dúvida, esconda e avise |

## Erros de conduta (os que mais irritam o usuário)

| Errado | Certo |
|---|---|
| Dizer "exatamente como solicitado" sem medir | Rodar `conferir()` em cada peça e copiar o resultado |
| Esconder uma diferença ("a biela tem 50 mm, mas…" não dito) | Listar toda diferença na tabela final, mesmo pequena |
| Tirar várias fotos "para conferir" | Conferir com números; **uma** foto só no final, se pedida |
| Salvar imagens/arquivos que ninguém pediu | Salvar só o .blend; render em arquivo só se pedido |
| Mandar o usuário copiar e colar código | Executar você mesmo com `execute_blender_code` |
| Repetir a mesma tentativa 5 vezes | Depois de 2 falhas iguais, pare, mostre o erro e proponha outro método |
