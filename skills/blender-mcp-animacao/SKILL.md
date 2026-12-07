---
name: blender-mcp-animacao
version: "1.5.1"
description: Use sempre que for ANIMAR algo no Blender pelas ferramentas mcp__blender__ (MCP for Blender) — motor girando com pistões e bielas, engrenagens, objetos girando ou quicando, câmera orbitando, render de vídeo MP4 e exportar animação para Unity (FBX) ou web (GLB). Traz biblioteca anim3d, receitas testadas no Blender 5.3 e erros comuns.
---

# Animação no Blender pelo MCP

Você está no computador do usuário com o Blender aberto e conectado pelo MCP for Blender.
Você **faz o trabalho**: chama `mcp__blender__execute_blender_code` você mesmo. Nunca peça para o
usuário copiar e rodar código.

Arquivos desta skill:
- `scripts/anim3d.py` — biblioteca (posições em **mm**, ângulos em **graus**, tempo em **quadros**).
- `references/receitas.md` — receitas testadas: motor girando, câmera orbitando, bola quicando, engrenagens, vídeo, exportar para Unity/web, **vídeo vitrine do V8 com som e fumaça (Reels)**.
- `references/erros-comuns.md` — o que fazer quando der erro ou a animação sair estranha.

Se o pedido também envolve **modelar** peças, use junto a skill `blender-mcp-modelagem` (mesmas convenções).

---

## Regras de ouro

1. **Não reabra o arquivo** e **não apague** nada que você não criou. Animar não exige apagar objetos.
2. **Uma etapa por chamada** de `execute_blender_code`. Cada chamada começa com o Python vazio: recarregue com `import anim3d as a`.
3. **Grave quadros-chave** (keyframes) com a biblioteca. Não use drivers com expressões Python: não exportam para Unity/web e podem ser bloqueados pelo "Auto Run Python Scripts".
4. **No Blender 5.x NÃO existe `action.fcurves`.** Para mexer em curvas use `a.curvas(obj)`, `a.interpolacao(...)`, `a.repetir(...)`.
5. **Confira com números, não com fotos**: `a.posicao_em(obj, quadro)` e, para motores, `a.conferir_motor(...)` (erro tem que dar ~0).
6. **Loop perfeito**: o último quadro da cena é `inicio + periodo - 1` (o quadro seguinte já é igual ao primeiro). As funções prontas já ajustam isso.
7. **Render de vídeo só se o usuário pedir**, e avise antes que leva minutos. Para mostrar, prefira `render_quadro` de 1 quadro ou nenhum render.
8. **Exportar com `a.exportar()`**: ela já sai com UM clipe só. O padrão do exportador FBX gera centenas de "takes" inúteis.
9. **Duas falhas iguais = pare.** Mostre o erro exato e consulte `references/erros-comuns.md`.
10. **Relatório final honesto**: duração (quadros e segundos), o que se move, resultado do `conferir_motor`/`posicao_em`, se salvou.

---

## Fluxo de trabalho

### Etapa 0 — Carregar a biblioteca (uma vez por sessão do Blender)

```python
import sys, os, importlib.util
p = os.path.expanduser("~/.claude/skills/blender-mcp-animacao/scripts/anim3d.py")
# se a skill estiver em outra pasta, use o "Base directory" mostrado ao carregar a skill + "/scripts/anim3d.py"
spec = importlib.util.spec_from_file_location("anim3d", p)
mod = importlib.util.module_from_spec(spec); sys.modules["anim3d"] = mod; spec.loader.exec_module(mod)
import anim3d as a
print(a.ajuda())
```

### Etapa 1 — Planejar em texto

Diga ao usuário: o que se move, por quantos quadros, a quantos fps (padrão 24), se repete em loop.
Ex.: "virabrequim dá 1 volta em 48 quadros (2 s a 24 fps), em loop; pistões e bielas acompanham".

### Etapa 2 — Configurar a cena e gravar os movimentos

```python
import anim3d as a
print(a.configurar(fps=24, inicio=1, fim=48))
a.girar_continuo("Helice", eixo="Z", voltas=1, inicio=1, periodo=48)
```

### Etapa 3 — Conferir com números

```python
import anim3d as a
for q in (1, 13, 25, 37):
    print(a.posicao_em("Helice", q))
```

### Etapa 4 — Salvar e responder

`print(a.salvar())`, e diga a duração, o que anima e o resultado das conferências.
Para o usuário ver: barra de espaço no Blender toca a animação.

---

## Referência rápida da anim3d

| Grupo | Funções |
|---|---|
| Cena | `configurar(fps, inicio, fim)` · `quadro(n)` |
| Chaves | `chave(obj, quadro, local=(mm), rot=(graus), escala=)` · `curvas(obj)` · `interpolacao(objs, "LINEAR"/"BEZIER"/"CONSTANT")` · `repetir(objs)` · `limpar_animacao(objs)` · `quantas_chaves(obj)` · `posicao_em(obj, quadro)` |
| Prontos | `girar_continuo(obj, eixo, voltas, inicio, periodo, sentido)` · `engrenar(motora, movida, dentes_motora, dentes_movida, eixo, periodo)` · `quicar(obj, altura, quiques, quadros_por_quique, chao)` · `orbita_camera(centro, raio, altura, inicio, periodo)` |
| Motor | `cilindros_por_nome(angulos_moentes, bancos)` · `animar_motor(cilindros, virabrequim, centro, curso, entre_centros, voltas, quadros_por_volta)` · `conferir_motor(cilindros, ...)` |
| Render | `render_quadro(caminho.png, quadro)` · `render_video(caminho.mp4, motor, largura, altura, amostras)` · `motor_render("EEVEE")` |
| Vídeo vitrine | `video_vitrine_v8(formato="reels")` · `animar_motor_rpm(cilindros, segundos)` · `som_motor_v8(wav, segundos)` · `fumaca_escape(pontas, segundos)` · `animar_valvulas_v8()` · `conferir_valvulas_v8()` — receita 8 · `antes_e_depois()` — receita 9 |
| Exportar | `exportar(caminho.fbx ou .glb, coleção_ou_lista)` · `salvar()` |

## Conceitos que evitam erro

- **Quadro-chave** = "neste quadro, o objeto está aqui". O Blender preenche os quadros do meio.
- **Interpolação**: `LINEAR` = velocidade constante (máquinas, giros); `BEZIER` = começa e termina suave (objetos, câmera); `CONSTANT` = pula.
- **Motor**: a biblioteca grava, quadro a quadro, a posição de cada pistão e o ângulo de cada biela a partir do giro do virabrequim. Não tente fazer isso com uma rotação só na biela: o olhal sai do moente.
- **Origem**: um objeto gira em volta da própria origem. `animar_motor` já põe a origem do virabrequim no eixo; para outros objetos, confira a origem antes de girar.
- **Exportar**: Unity → `.fbx`; web/Godot → `.glb`. Sempre com `a.exportar(...)`.
