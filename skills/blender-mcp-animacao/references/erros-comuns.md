# Erros comuns de animação e como resolver

## Erros de execução

| Mensagem / sintoma | Causa | Solução |
|---|---|---|
| `'Action' object has no attribute 'fcurves'` | Código antigo: no Blender 5.x as curvas ficam em camadas/slots (`layers → strips → channelbag(slot).fcurves`) | Use `a.curvas(obj)`, `a.interpolacao(...)`, `a.repetir(...)` |
| `ModuleNotFoundError: No module named 'anim3d'` | Blender reiniciado ou biblioteca não carregada | Rode a Etapa 0 de novo |
| `PermissionError` ao carregar (Blender da Microsoft Store) | Sem permissão de ler a pasta `.claude` | Copie `scripts/anim3d.py` para a pasta do `.blend` e carregue de lá: `p = os.path.join(os.path.dirname(bpy.data.filepath), "anim3d.py")` |
| `KeyError: Nenhum cilindro encontrado com nomes tipo 'A1_Pistao'` | Motor com outros nomes | Monte a lista `cilindros` à mão (mesmo formato de `cilindros_por_nome`) ou renomeie |
| `enum "FFMPEG" not found` / vídeo não sai | Blender 5.x: vídeo é `image_settings.media_type = "VIDEO"` | Use `a.render_video(...)` |
| `enum "BLENDER_EEVEE_NEXT" not found` | No 5.x voltou a ser `BLENDER_EEVEE` | Use `motor="EEVEE"` nas funções da anim3d |
| Render de vídeo dá tempo esgotado / Blender "trava" | Vídeo inteiro numa chamada só | Renderize por partes (`inicio=`, `fim=`) ou peça ao usuário Ctrl+F12 |
| Driver com `#` fica vermelho / "Auto Run disabled" | Expressão Python em driver bloqueada por segurança | Não use drivers: grave quadros-chave com a anim3d |

## Erros de resultado (rodou, mas a animação está errada)

| Sintoma | Causa provável | Como confirmar | Solução |
|---|---|---|---|
| Biela "sai" do moente no meio do giro | Girou só o virabrequim/biela com uma rotação simples | `a.conferir_motor(...)` dá erro > 0 | Use `a.animar_motor(...)` (posição de cada quadro calculada) |
| Virabrequim gira "torto", dando voltas em volta de outro ponto | Origem fora do eixo | `a.posicao_em("Virabrequim", 1)` ≠ centro do eixo | `animar_motor` já corrige; para outros objetos, mude a origem antes de girar |
| `conferir_motor` com erro grande | Parâmetros diferentes da montagem (centro, curso, entre_centros, ângulos) | Compare com os valores usados na modelagem | Use exatamente os mesmos números |
| Tranco/parada a cada volta | Loop com quadro repetido, ou interpolação BEZIER | Primeiro e último quadro tocados são iguais | `LINEAR` + `repetir`, fim da cena = `inicio + periodo - 1` |
| Objeto gira para o lado errado | Sentido | `posicao_em` em 2 quadros | `sentido=-1` |
| Engrenagens "batem" dente com dente | Faltou defasar meio dente na modelagem | Olhar de cima no quadro 1 | Gire a movida 360/dentes/2 graus ANTES de `engrenar` |
| Bola atravessa o chão | `chao` errado (é a altura do CENTRO da bola no contato) | `posicao_em("Bola", quadro_do_chao)` | `chao` = raio (se o chão está em z = 0) |
| Câmera não enquadra | `centro`/`raio` da órbita errados | Numpad 0 no quadro 1 | `centro` = meio do objeto; `raio` ≈ 2–3 × tamanho |
| Animação "some" depois de mexer | `limpar_animacao` foi chamada, ou peça recriada | `a.quantas_chaves(obj)` = 0 | Grave de novo |

## Exportar para Unity / web

| Sintoma | Causa | Solução |
|---|---|---|
| Unity mostra centenas/milhares de clipes ("A1_Pistao\|B4_BielaAction"…) | Padrão do FBX: `bake_anim_use_all_actions=True` cruza todas as ações com todos os objetos | `a.exportar(...)` (desliga isso: sai 1 take "Scene") |
| GLB com uma animação por peça (49 clipes) | `export_animation_mode` "SCENE"/"ACTIONS" | `a.exportar(...)` usa `ACTIVE_ACTIONS` (1 animação) |
| Exportação do FBX demora mais de 1 minuto | Mesmo problema das takes cruzadas | Idem |
| Na Unity o motor fica gigante/minúsculo ou deitado | Escala/eixos | `a.exportar` já usa `FBX_SCALE_ALL`, Y para cima |
| Na Unity a animação toca uma vez e para | Loop desligado no clipe | Na importação: Animation → marque **Loop Time** |

## Conduta

| Errado | Certo |
|---|---|
| Dizer "está animado" sem conferir | `posicao_em` em 3–4 quadros / `conferir_motor` |
| Renderizar vídeo sem o usuário pedir | Oferecer; prévia de 1 quadro se precisar mostrar |
| Tirar várias fotos para ver o movimento | Números de `posicao_em`; o usuário aperta espaço no Blender |
| Apagar e recriar peças para animar | Animar as peças que já existem |


## Vídeo MP4 sai MUDO (faixa de áudio existe, mas em silêncio)
Causa: `scene.render.use_sequencer = False`. O som colocado no sequenciador (strip de som) só é mixado no
render quando o sequenciador está ligado. Ligue (`True`): se o sequenciador só tem som, a imagem continua vindo
da cena 3D. Conserto sem renderizar de novo: juntar o WAV ao MP4 com ffmpeg
(`ffmpeg -i video.mp4 -i som.wav -map 0:v -map 1:a -c:v copy -c:a aac video_com_som.mp4`).
