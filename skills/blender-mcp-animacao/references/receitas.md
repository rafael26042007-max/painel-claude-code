# Receitas de animação testadas (Blender 5.3 + anim3d)

Todas foram **rodadas de verdade** no Blender 5.3. Antes de qualquer uma, carregue a biblioteca (SKILL.md, Etapa 0).
Cada bloco = **uma** chamada de `execute_blender_code`.

## Índice
1. Motor girando (V8 ou qualquer motor da receita da skill de modelagem)
2. Câmera dando volta no objeto (turntable)
3. Bola quicando
4. Engrenagens girando juntas
5. Prévia em imagem e vídeo MP4
6. Exportar a animação para Unity (FBX) e web (GLB)
7. Animar qualquer coisa com quadros-chave (método)
8. Vídeo vitrine do V8 para Instagram (Reels): rotação de show, som, fumaça, câmera e corte
9. Antes × depois do render (maquete cinza → render final, com linha que varre a tela)

---

## 1. Motor girando

Funciona com motores montados pela receita de motor da `blender-mcp-modelagem` (nomes `A1_Pistao`, `A1_Biela`,
`Virabrequim`…), mesmo se as peças estiverem organizadas em subcoleções.

```python
import anim3d as a
cil = a.cilindros_por_nome([0, 180, 180, 0], bancos={"A": -45, "B": 45})
print("cilindros:", [c["nome"] for c in cil])
print(a.configurar(fps=24, inicio=1, fim=48))
r = a.animar_motor(cil, centro=(0, 0, 150), curso=86, entre_centros=145, voltas=1, quadros_por_volta=48)
print(r)
a.conferir_motor(cil, centro=(0, 0, 150), curso=86, entre_centros=145, quadros=list(range(1, 97, 5)))  # inclui depois do loop
for q in (1, 13, 25, 37):
    print("A1_Pistao", a.posicao_em("A1_Pistao", q)["posicao_mm"], "| Virabrequim rot", a.posicao_em("Virabrequim", q)["rotacao_graus"])
```

Saída esperada (V8 plano, centro do virabrequim em (0, 0, 150)):
```
cilindros: ['A1', 'B1', 'A2', 'B2', 'A3', 'B3', 'A4', 'B4']
{'cilindros': 8, 'quadros': 48, 'chaves_por_objeto': 49, 'fim_da_cena': 48}
[conferir_motor] 20 quadros × 8 cilindros: maior erro = 0.000 mm → OK
```
- Os parâmetros (`centro`, `curso`, `entre_centros`, ângulos dos moentes e das fileiras) têm que ser **os mesmos da montagem**.
- Mais rápido/mais devagar: mude `quadros_por_volta` (24 = 1 volta por segundo a 24 fps). Mais voltas: `voltas=2`.
- Outros motores: 4 em linha → `bancos={"A": 0}`; V6 60° → `bancos={"A": -30, "B": 30}` com 3 moentes.
- A conferência roda quadros **depois do fim** de propósito: prova que o loop continua encaixado.

---

## 2. Câmera dando volta no objeto (turntable)

```python
import anim3d as a
a.configurar(fps=24, inicio=1, fim=120)                       # 5 segundos
cam = a.orbita_camera(centro=(0, 173, 190), raio=700, altura=350, inicio=1, periodo=120)
for q in (1, 31, 61, 91):
    print("câmera", a.posicao_em(cam, q)["posicao_mm"])
```

Esperado: `(0, -527, 540)`, `(700, 173, 540)`, `(0, 873, 540)`, `(-700, 173, 540)` — volta completa, sempre a 700 mm.
`centro` = meio do objeto (use `medidas` da skill de modelagem para achar). A câmera vira filha do vazio `Orbita_Pivo`.

---

## 3. Bola quicando

```python
import anim3d as a
# a bola já existe (ex.: esfera de Ø100 mm chamada "Bola" com a base no chão)
fim = a.quicar("Bola", altura=400, quiques=4, quadros_por_quique=24, inicio=1, chao=50)
a.configurar(fps=24, inicio=1, fim=fim)
print("termina no quadro", fim, [a.posicao_em("Bola", q)["posicao_mm"][2] for q in (1, 13, 25)])
```

`chao` = altura (mm) do **centro** da bola quando ela encosta no chão (raio, se a base está em z = 0).
No chão a curva é "quebrada" (bate e volta); no alto é suave (desacelera) — é o que dá o peso do quique.

---

## 4. Engrenagens girando juntas

Use com o par da receita 4 da skill de modelagem (`Eng_20` e `Eng_40`, já defasadas meio dente):

```python
import anim3d as a
r = a.engrenar("Eng_20", "Eng_40", 20, 40, eixo="Z", periodo=96)
a.configurar(fps=24, inicio=1, fim=96)
print(r)
for q in (1, 49, 97):
    print(q, a.posicao_em("Eng_20", q)["rotacao_graus"][2], a.posicao_em("Eng_40", q)["rotacao_graus"][2])
```

Esperado: `{'voltas_motora': 2, 'voltas_movida': 1.0, 'periodo': 96}` — a pequena dá 2 voltas, a grande 1, ao contrário.
A defasagem de meio dente feita na modelagem é mantida (a animação parte do ângulo atual).

---

## 5. Prévia em imagem e vídeo MP4

Só se o usuário pedir. Avise o tempo antes (EEVEE: segundos por quadro; Cycles: bem mais).

```python
import anim3d as a, bpy, os
pasta = os.path.dirname(bpy.data.filepath)                 # salva junto do .blend
print(a.render_quadro(os.path.join(pasta, "previa_q1.png"), 1, motor="EEVEE", largura=1280, altura=720))
```

```python
import anim3d as a, bpy, os
pasta = os.path.dirname(bpy.data.filepath)
print(a.render_video(os.path.join(pasta, "motor.mp4"), motor="EEVEE", largura=1280, altura=720, amostras=16))
```

Vídeo longo pode passar do tempo limite do MCP: renderize por partes (`inicio=`, `fim=`) ou peça para o
usuário apertar Ctrl+F12 no Blender.

---

## 6. Exportar a animação (Unity / web)

```python
import anim3d as a, bpy, os
pasta = os.path.dirname(bpy.data.filepath)
print(a.exportar(os.path.join(pasta, "V8_animado.fbx"), "V8"))      # Unity
print(a.exportar(os.path.join(pasta, "V8_animado.glb"), "V8"))      # web / Godot / Three.js
```

Testado: o FBX sai com **1 take ("Scene")** e o GLB com **1 animação ("Animation")** com as 97 curvas juntas.
Na Unity: arraste o .fbx para Assets → aba Animation do import → o clipe "Scene" já vem; marque **Loop Time**.

---

## 7. Animar qualquer coisa com quadros-chave (método)

```python
import anim3d as a
a.configurar(fps=24, inicio=1, fim=72)
a.chave("Porta", 1,  rot=(0, 0, 0))
a.chave("Porta", 36, rot=(0, 0, 95))      # abre
a.chave("Porta", 72, rot=(0, 0, 0))       # fecha
a.interpolacao("Porta", "BEZIER")         # suave
print(a.posicao_em("Porta", 36))
```

1. Liste os momentos importantes (pose inicial, pontos de virada, pose final) com o quadro de cada um.
2. Grave uma `chave` em cada momento (só as propriedades que mudam).
3. Escolha a interpolação: máquina → `LINEAR`; coisa viva/objeto → `BEZIER`.
4. Se for repetir para sempre: primeira e última pose iguais + `a.repetir(obj)`.
5. Confira com `posicao_em` em 3–4 quadros. Gire em volta da origem certa (confira a origem antes).


---

## 8. Vídeo vitrine do V8 para Instagram (Reels)

Pré-requisito: V8 completo com oficina (receita 10 da `blender-mcp-modelagem`: `m.oficina_biturbo_v8()`).
Esta chamada só PREPARA o vídeo (uns 5 s). Quem renderiza é o usuário, com **Ctrl+F12**.

```python
import anim3d as a
print(a.video_vitrine_v8(formato="reels", segundos=15))     # "horizontal" = 1920×1080 (YouTube)
```

O que ela monta:
- **rotação de show** (`PERFIL_SHOW`): arranque, pega em 1,1 s, marcha lenta, acelerada curta, acelerada longa
  até 6300 rpm, volta à lenta. Na tela é "câmera lenta" (`voltas_visuais`), senão a 30 quadros/s vira borrão;
- **câmera** dá uma volta completa (começa e termina igual: o Reels repete sem emenda);
- **corte**: quando a câmera passa pela frente, `Carcaca_Frente` (inclui a tampa do câmbio), o radiador e a
  correia somem e aparecem pistões, bielas, virabrequim e engrenagens; depois voltam;
- **fumaça** de volume nas ponteiras (`fumaca_escape`), forte quando pega e quando acelera;
- **som** de V8 sintetizado no ritmo da rotação (`som_motor_v8` → WAV ao lado do .blend, no sequenciador);
- saída MP4 H.264 + AAC na pasta `video/` ao lado do .blend; EEVEE com desfoque de movimento.

Render (avise o usuário ANTES): feche Ollama/Painel e programas pesados (placa de vídeo dividida congela o
PC), deixe a vista 3D em Solid e use Render → Render Animation (Ctrl+F12). 450 quadros ≈ 10–25 min.

Desde a 1.4: com o trem de válvulas da modelagem (receita 10), o vídeo também anima **válvulas, tuchos,
varetas, balancins e a chama de cada cilindro** (`animar_valvulas_v8`), e a "pessoa filmando" mostra os pistões
pela frente e depois anda até o **câmbio aberto** (`ROTEIRO_MAO`, `ALVO_MAO`, `ABRE_FECHA_MAO`).
O som tem harmônicos das explosões (como um V8 de verdade num dinamômetro), ronco de admissão, assobio do
turbo e o "psssh tu-tu-tu" do alívio.


---

## 9. Antes × depois do render

Depois da receita 8 (`video_vitrine_v8`). Um Ctrl+F12 só faz as duas versões e junta:

```python
import anim3d as a
print(a.antes_e_depois(inicio_s=3.0, fim_s=5.5))     # a linha varre a tela entre 3 s e 5,5 s
```

- cria a cena **"Antes"** (mesmos objetos e câmera) em **Workbench**: maquete cinza com sombras e contorno;
  sem fumaça, sem chamas;
- a cena principal continua em EEVEE (o **depois**);
- o **compositor** junta as duas com uma **linha branca** que anda da esquerda para a direita, com os
  rótulos ANTES/DEPOIS presos na câmera;
- o som continua o mesmo; saída em `video/V8_antes_depois_reels.mp4`.

Voltar ao vídeo normal: `a.antes_e_depois_desligar()`.
Custo: cada quadro renderiza as duas cenas (o Workbench é bem rápido, uns 10% a mais de tempo).
