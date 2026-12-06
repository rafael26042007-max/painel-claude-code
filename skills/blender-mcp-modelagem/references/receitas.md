# Receitas testadas (Blender 5.3 + mcp3d)

Todas estas receitas foram **rodadas de verdade** no Blender 5.3: medidas conferidas com `conferir()`
e malhas sem arestas abertas. Use como modelo — copie a estrutura, troque as medidas.

Antes de qualquer receita, a biblioteca precisa estar carregada (ver SKILL.md, "Etapa 0").
Cada receita começa com `import mcp3d as m`. **Mande uma etapa por chamada** de `execute_blender_code`
(os blocos abaixo estão separados por comentários `# ---`).

## Índice
1. Pistão + anéis + pino + biela (conjunto de motor)
2. Parafuso M10 + porca + arruela
3. Flange com furos em círculo
4. Par de engrenagens engrenadas
5. Caixa oca com tampa
6. Como pensar uma peça nova (método)
7. Motor V8 a 90° com virabrequim (usa as funções de motor)
8. Carcaça do V8 (bloco, cabeçotes, cárter) em duas metades + prova de folgas
9. Acabamento de render do V8: detalhes, coletores, polia, volante, materiais, chanfro e luz
10. V8 biturbo completo na oficina: periféricos, radiador, câmbio com engrenagens, turbos, cavalete

---

## 1. Pistão + anéis + pino + biela

Geometria de referência (pino deitado no eixo **X**; a biela fica no plano **YZ**):

```
        Z
        ↑     ┌─────────┐  ← topo do pistão (PZ + 30), rebaixo de 2 mm
        │     │═════════│  ← canaletas/anéis (perto do topo)
   PZ ──┼──── │  (pino) │  ← furo do pino no eixo X, na altura PZ
        │     └──┬───┬──┘
        │        │ I │     ← corpo da biela (perfil I), 22 mm de espessura em X
        │       ╭┴───┴╮
 PZ-145 ┼──     │  ◯  │    ← olhal grande (Ø85, furo Ø55), 145 mm abaixo do pino
        │       ╰─────╯
        └──────────────→ Y
```

Pontos que fazem dar certo:
- Olhal de cima **com centro exatamente no centro do pino**; olhal de baixo **145 mm abaixo** — os dois com `eixo="X"`.
- Corpo desenhado com `perfil_extrudado(..., plano="YZ")`: pontos (y, z) **entrando na parede** de cada olhal.
- Corpo **0,2 mm mais fino** que os olhais (faces no mesmo plano estragam o UNION).
- Cortadores passam 0,05–0,1 mm para fora (sem película sobrando).
- `origem_em("Biela", (0, 0, PZ))` no fim: a biela gira em volta do pino.

```python
# ===== RECEITA 1: PISTÃO + ANÉIS + PINO + BIELA (pino no eixo X, centro em Z = 200 mm) =====
import mcp3d as m

COL = "Motor_Teste"
PZ = 200          # altura (mm) do centro do pino
m.colecao(COL)

# --- 1. Pistão: Ø86 x 60, centro na altura do pino ---
m.cilindro("Pistao", 86, 60, centro=(0, 0, PZ), col=COL)
topo = PZ + 30
# rebaixo de 2 mm no topo (cortador passa 0,1 mm para fora)
m.boolean("Pistao", m.cilindro("_rebaixo", 70, 2.1, centro=(0, 0, topo - 1 + 0.05), col=COL))
# 3 canaletas: 1,5 mm de altura, 2 mm de profundidade (Ø86 → Ø82), 3 mm entre elas
canaletas = [topo - 4 - 0.75, topo - 4 - 0.75 - 4.5, topo - 4 - 0.75 - 9.0]
for i, z in enumerate(canaletas):
    m.boolean("Pistao", m.tubo(f"_canaleta{i}", 87, 82, 1.5, centro=(0, 0, z), col=COL))
# furo do pino atravessando no eixo X
m.furo("Pistao", 22, 100, centro=(0, 0, PZ), eixo="X")
m.conferir("Pistao", x=86, y=86, z=60)

# --- 2. Anéis: seção retangular (tubo), rentes à parede do pistão ---
for nome, z in zip(("Anel_1", "Anel_2", "Anel_Oleo"), canaletas):
    m.tubo(nome, 86, 82.4, 1.4, centro=(0, 0, z), col=COL)

# --- 3. Pino: Ø22 x 70, deitado no eixo X ---
m.cilindro("Pino", 21.9, 70, centro=(0, 0, PZ), eixo="X", col=COL)
m.conferir("Pino", x=70, y=21.9, z=21.9)

# --- 4. Biela: plano YZ, espessura no X; olhal de cima no pino, olhal de baixo 145 mm abaixo ---
ESP = 22
m.tubo("_olhal_cima", 34, 22, ESP, centro=(0, 0, PZ), eixo="X", col=COL)
m.tubo("_olhal_baixo", 85, 55, ESP, centro=(0, 0, PZ - 145), eixo="X", col=COL)
# corpo: trapézio entre os olhais (pontos (y, z) em mm), entrando um pouco na parede de cada olhal
corpo = [(-8, PZ - 12), (8, PZ - 12), (16, PZ - 109), (-16, PZ - 109)]
# corpo 0,2 mm mais fino que os olhais: faces no MESMO plano estragam o boolean UNION
m.perfil_extrudado("Biela", corpo, ESP - 0.2, plano="YZ", col=COL)
# perfil "I": rebaixo de 6 mm dos dois lados do corpo
miolo = [(-4, PZ - 22), (4, PZ - 22), (10, PZ - 100), (-10, PZ - 100)]
for lado in (+1, -1):
    m.boolean("Biela", m.perfil_extrudado("_rebaixo_I", miolo, 6.1,
                                          centro=(lado * ((ESP - 0.2) / 2 - 3 + 0.05), 0, 0), plano="YZ", col=COL))
m.boolean("Biela", "_olhal_cima", "UNION")
m.boolean("Biela", "_olhal_baixo", "UNION")
m.origem_em("Biela", (0, 0, PZ))         # gira em volta do pino
m.conferir("Biela", x=ESP)                # espessura
print("entre centros:", m.distancia((0, 0, PZ), (0, 0, PZ - 145)), "mm")

# --- 5. Acabamento e materiais ---
m.bevel("Pistao", 0.5)
m.bevel("Biela", 0.8)
for nome in ("Pistao", "Pino", "Biela", "Anel_1", "Anel_2", "Anel_Oleo"):
    m.suavizar(nome)
m.aplicar_material("Pistao", m.material("Aluminio", pronto="aluminio"))
m.aplicar_material(["Pino", "Biela"], m.material("Aco_Escuro", pronto="aco_escuro"))
m.aplicar_material(["Anel_1", "Anel_2", "Anel_Oleo"], m.material("Ferro_Cinza", pronto="ferro_cinza"))

# --- 6. Câmera e conferência final ---
m.enquadrar_camera(COL)
m.relatorio(COL)
```

Resultado esperado do `relatorio`:
```
Pistao  tam(mm)=85.94x85.94x60.0  centro(mm)=(0.0, 0.0, 200.0)
Anel_1  tam(mm)=86.0x86.0x1.4     centro(mm)=(0.0, 0.0, 225.25)
Pino    tam(mm)=70.0x21.9x21.9    centro(mm)=(0.0, 0.0, 200.0)
Biela   tam(mm)=22.0x84.93x204.46 centro(mm)=(0.0, 0.0, 114.77)
```
(85,94 em vez de 86 é normal: o cilindro tem 64 lados, não é um círculo perfeito.)

---

## 2. Parafuso M10 + porca + arruela

```python
import bpy
import mcp3d as m
# ===== RECEITA 2: PARAFUSO M10 x 40 + PORCA + ARRUELA =====
COL = "Fixadores"
m.colecao(COL)
X0 = 150                                            # tudo deslocado 150 mm em X para não misturar com o motor
m.prisma_hexagonal("Parafuso", 16, 6.4, centro=(X0, 0, 40 + 3.2), col=COL)       # cabeça (chave 16)
m.cilindro("_corpo", 10, 40.1, centro=(X0, 0, 20), col=COL)                       # haste Ø10 x 40
m.boolean("Parafuso", "_corpo", "UNION")
m.tubo("Arruela", 21, 10.5, 2, centro=(X0, 0, 10 + 1), col=COL)
m.prisma_hexagonal("Porca", 16, 8, centro=(X0, 0, 10 - 4), col=COL)
m.furo("Porca", 10, 9, centro=(X0, 0, 10 - 4))
for n in ("Parafuso", "Porca"):
    m.bevel(n, 0.6, segmentos=2)
    m.suavizar(n)
m.aplicar_material(["Parafuso", "Porca", "Arruela"], m.material("Aco", pronto="aco"))
m.conferir("Parafuso", z=46.4)
m.conferir("Porca", z=8)
```

Sem rosca de propósito (fica leve). Se pedirem rosca de verdade: use um modificador Screw num perfil
triangular, ou deixe como textura — avise o usuário da escolha.

---

## 3. Flange com furos em círculo

```python
import bpy
import mcp3d as m
# ===== RECEITA 3: FLANGE Ø120 COM 6 FUROS E FURO CENTRAL =====
COL = "Flange"
m.colecao(COL)
Y0 = 180
m.tubo("Flange", 120, 40, 12, centro=(0, Y0, 6), col=COL)
for i, (x, y, z) in enumerate(m.posicoes_circulo(6, 90, centro=(0, Y0, 6))):    # furos num círculo de Ø90
    m.furo("Flange", 11, 14, centro=(x, y, z))
m.bevel("Flange", 1.0)
m.suavizar("Flange")
m.aplicar_material("Flange", m.material("Ferro_Fundido", pronto="ferro_cinza"))
m.conferir("Flange", x=120, y=120, z=12)
```

`posicoes_circulo(qtd, diametro, centro)` serve para qualquer padrão circular: furos, parafusos de roda, aletas.

---

## 4. Par de engrenagens engrenadas

```python
import bpy
import mcp3d as m
# ===== RECEITA 4: PAR DE ENGRENAGENS (módulo 2: 20 e 40 dentes, engrenadas) =====
COL = "Engrenagens"
m.colecao(COL)
Y1 = -180
m.engrenagem("Eng_20", 20, 2, 10, furo=8, centro=(0, Y1, 5), col=COL)
# distância entre centros = módulo × (z1 + z2) / 2 = 2 × 60 / 2 = 60 mm
m.engrenagem("Eng_40", 40, 2, 10, furo=12, centro=(60, Y1, 5), col=COL)
m.girar("Eng_40", z=360 / 40 / 2)            # meio dente: o dente de uma entra no vão da outra
m.aplicar_material(["Eng_20", "Eng_40"], m.material("Latao", pronto="latao"))
m.conferir("Eng_20", z=10)
print("Eng_20 externo:", m.medidas("Eng_20")["x"], "mm (esperado ~44)")
print("Eng_40 externo:", m.medidas("Eng_40")["x"], "mm (esperado ~84)")
```

Regras de engrenagem: **mesmo módulo** nas duas; distância entre centros = módulo × (z1 + z2) / 2;
gire uma delas **meio dente** (360 / dentes / 2 graus) para os dentes se encaixarem.

---

## 5. Caixa oca com tampa

```python
import bpy
import mcp3d as m
# ===== RECEITA 5: CAIXA OCA COM TAMPA (parede de 3 mm) =====
COL = "Caixa"
m.colecao(COL)
X1 = -200
m.caixa("Caixa", 100, 70, 50, centro=(X1, 0, 25), col=COL)
m.boolean("Caixa", m.caixa("_miolo", 94, 64, 50, centro=(X1, 0, 25 + 3), col=COL))   # fundo de 3 mm, aberta em cima
m.caixa("Tampa", 100, 70, 3, centro=(X1, 0, 50 + 1.5 + 10), col=COL)                 # 10 mm acima: dá para ver dentro
m.caixa("_aba", 93.6, 63.6, 4, centro=(X1, 0, 50 + 10 - 2), col=COL)               # encaixe por dentro da parede
m.boolean("Tampa", "_aba", "UNION")
for n in ("Caixa", "Tampa"):
    m.bevel(n, 1.0)
m.aplicar_material(["Caixa", "Tampa"], m.material("Plastico", pronto="plastico_branco"))
m.conferir("Caixa", x=100, y=70, z=50)

m.esconder("Cube")
m.enquadrar_camera([o for o in bpy.data.objects if o.type == "MESH" and not o.hide_get()], distancia_fator=1.3)
```

---

## 6. Como pensar uma peça nova (método)

1. **Desenhe em texto antes**: escreva uma tabela com cada parte, medida, eixo e posição (como o desenho
   da receita 1). Decida onde fica o ponto (0, 0, 0) e em qual eixo cada coisa "corre".
2. **Quebre em formas simples**: cilindro, tubo, caixa, sextavado, perfil 2D extrudado.
   Quase toda peça mecânica é "forma simples ± furos ± rebaixos".
3. **Somar e tirar**: monte com `boolean(..., "UNION")` e recorte com `boolean(...)`/`furo(...)`.
   Cortador sempre um pouco maior que a peça na direção do corte.
4. **Uma etapa por chamada**, e `conferir()` logo depois de cada peça.
5. **Acabamento por último**: bevel → suavizar → materiais. Bevel antes de boolean atrapalha o boolean.
6. **Posicione no fim**: monte tudo em volta de um ponto fácil (ex.: o pino) e use `mover()` se o pedido
   pedir outra altura.

---

## 7. Motor V8 a 90° (virabrequim plano) — 8 pistões, 8 bielas, virabrequim

Testada no Blender 5.3 rodando **cada etapa numa chamada separada** (como no MCP): encaixe de todas as
bielas no moente com erro 0,0 mm e malhas limpas. Usa as funções de motor da mcp3d, que já fazem a
conta de onde cada pistão fica e o ângulo de cada biela — **não calcule isso na mão**.

Convenções:
- O **virabrequim corre no eixo Y**; centro em (0, 0, 150) mm.
- Fileira **A** inclinada **-45°** e fileira **B** **+45°** (V de 90°), girando em volta de Y.
- Virabrequim plano: moentes a **0°, 180°, 180°, 0°**. Curso 86 mm (raio 43), biela de 145 mm entre centros.
- Cada moente recebe **duas bielas** lado a lado (A e B), 22 mm cada, 1 mm de folga entre elas.
- Nomes: `A1_Pistao`, `A1_Anel_1..3`, `A1_Pino`, `A1_Biela` … até `B4_…`, e `Virabrequim`.

**Etapa 0 — preparar** (esconde o que já existe, sem apagar):
```python
import mcp3d as m
# deixa a cena limpa SEM apagar nada do usuário
for c in ("Motor_Teste", "Fixadores", "Collection"):
    print(c, "→ escondidos:", m.esconder_colecao(c))
m.colecao("V8")
```

**Etapa 1 — virabrequim:**
```python
import mcp3d as m
COL, CENTRO, ANGULOS = "V8", (0, 0, 150), [0, 180, 180, 0]
vira, moentes = m.virabrequim("Virabrequim", COL, ANGULOS, curso=86, passo=100, centro=CENTRO)
m.aplicar_material(vira, m.material("Aco_Forjado", pronto="aco"))
print("moentes (mm):", moentes)
m.relatorio(["Virabrequim"])
```

**Etapas 2 a 5 — um par de cilindros por moente.** Mande o MESMO código 4 vezes, trocando só `K = 1` por 2, 3 e 4.
Confira que todas as linhas terminam em `OK`:
```python
import mcp3d as m
K = 1                                   # número do moente: 1, 2, 3 ou 4 (uma chamada para cada)
COL, CENTRO, ANGULOS, ESP = "V8", (0, 0, 150), [0, 180, 180, 0], 22
mx, my, mz = m.centros_moentes(ANGULOS, curso=86, passo=100, centro=CENTRO)[K - 1]
for banco, angulo, dy in (("A", -45, -(ESP / 2 + 1)), ("B", +45, +(ESP / 2 + 1))):
    nome = f"{banco}{K}"
    pecas = m.pistao_completo(nome, COL)
    biela = m.biela_completa(f"{nome}_Biela", COL, espessura=ESP)
    pino, ang, erro = m.montar_cilindro(pecas, biela, (mx, my + dy, mz), angulo, CENTRO)
    print(f"{nome}: pino={pino} biela={ang}° erro_no_moente={erro} mm  → {'OK' if erro < 0.1 else 'ERRO'}")
```

**Etapa 6 — materiais, câmera, contagem e salvar:**
```python
import mcp3d as m
COL = "V8"
objs = list(m.bpy.data.collections[COL].objects)
m.aplicar_material([o for o in objs if o.name.endswith("_Pistao")], m.material("Aluminio", pronto="aluminio"))
m.aplicar_material([o for o in objs if o.name.endswith(("_Biela", "_Pino"))], m.material("Aco_Escuro", pronto="aco_escuro"))
m.aplicar_material([o for o in objs if "_Anel_" in o.name], m.material("Ferro_Cinza", pronto="ferro_cinza"))
m.enquadrar_camera(COL)
print("pistões:", sum(o.name.endswith("_Pistao") for o in objs), "| bielas:", sum(o.name.endswith("_Biela") for o in objs),
      "| anéis:", sum("_Anel_" in o.name for o in objs))
print("salvo:", m.salvar())
```

Resultado esperado (etapas 2–5):
```
A1: pino=(-121.75, 11.0, 271.75) biela=-57.1° erro_no_moente=0.0 mm  → OK
B1: pino=(121.75, 35.0, 271.75)  biela=57.1°  erro_no_moente=0.0 mm  → OK
A2: pino=(-78.75, 111.0, 228.75) biela=-32.9° erro_no_moente=0.0 mm  → OK
...
pistões: 8 | bielas: 8 | anéis: 24
```
Os cilindros 1 e 4 ficam no ponto morto superior (pino a ~172 mm do eixo) e os 2 e 3 no inferior.

Variações (só mudar as constantes — **não testadas**: confira que todo `erro_no_moente` dá ~0):
- **V8 "cruzado"** (cross-plane, de carro americano): `ANGULOS = [0, 90, 270, 180]`.
- **V6 a 60°**: `ANGULOS` com 3 moentes (ex.: [0, 120, 240]), fileiras a -30 e +30.
- **4 em linha**: só fileira A com ângulo 0, `ESP` = 22 e um pistão por moente (sem o deslocamento dy).
- **W** (como o W12/W24): é um V com mais fileiras — cada fileira é um ângulo; com mais de 2 por moente,
  aumente `comp_moente` no virabrequim para caber as bielas lado a lado e ajuste o `dy` de cada uma.

---

## 8. Carcaça do V8: bloco, cabeçotes, tampas de válvulas, cárter — em duas metades (trás + frente)

Testada no Blender 5.3 em volta do V8 da receita 7, **com o motor animado**: em 24 quadros da volta, as 49
peças que se movem não encostam em nenhuma das 12 metades da carcaça (`encostos` = 0), e as malhas saem
sem arestas abertas. Cada bloco abaixo = uma chamada.

A carcaça é dividida em **duas metades de verdade** no plano y = 173 mm: a de trás mantém o nome (`Bloco`,
`Cabecote_A`…) e a da frente vira `Bloco_Frente`, `Cabecote_A_Frente`… na subpasta `V8/Carcaca_Frente`.
Esconder/mostrar `Carcaca_Frente` = abrir/fechar o motor (ótimo para ver ele girando por dentro).

Organização final dentro da coleção V8:
`Virabrequim, Pistoes, Aneis, Pinos, Bielas` (se o motor já foi organizado) + `Bloco, Cabecotes, Tampas_Valvulas, Carter, Carcaca_Frente`.

Medidas amarradas ao V8 da receita 7:
- `deck = 222` mm do eixo do virabrequim (pistão no ponto morto superior chega a 218: sobra 4 mm).
- Camisas Ø87 (pistão Ø86); cavidade do virabrequim com raio 95 (biela + braços chegam a ~86).
- Furo dos mancais Ø61 (munhões Ø60) atravessando as paredes da frente e de trás.
- y dos cilindros: fileira A = 11, 111, 211, 311 · fileira B = 35, 135, 235, 335.

**Etapa 1 — bloco:**
```python
import mcp3d as m
YS_A, YS_B = [11, 111, 211, 311], [35, 135, 235, 335]     # y (mm) dos cilindros das fileiras A e B (receita 7)
col = m.colecao("Bloco", dentro_de="V8")                   # subpasta dentro do V8
m.bloco_motor_v(col, YS_A, YS_B, centro=(0, 0, 150), angulo_banco=45, diametro=86, deck=222)
m.relatorio(["Bloco"])
```

**Etapa 2 — cabeçotes, tampas e cárter:**
```python
import mcp3d as m
YS_A, YS_B = [11, 111, 211, 311], [35, 135, 235, 335]
m.cabecotes_v(m.colecao("Cabecotes", dentro_de="V8"), YS_A, YS_B, centro=(0, 0, 150), angulo_banco=45, deck=222)
m.mover_para_colecao(["Tampa_Valvulas_A", "Tampa_Valvulas_B"], "Tampas_Valvulas", dentro_de="V8")
m.carter(m.colecao("Carter", dentro_de="V8"), YS_A, YS_B, centro=(0, 0, 150))
m.relatorio(["Cabecote_A", "Cabecote_B", "Tampa_Valvulas_A", "Tampa_Valvulas_B", "Carter"])
```

**Etapa 3 — materiais e divisão em trás + frente:**
```python
import mcp3d as m
CARCACA = ["Bloco", "Cabecote_A", "Cabecote_B", "Tampa_Valvulas_A", "Tampa_Valvulas_B", "Carter"]
m.aplicar_material("Bloco", m.material("Ferro_Fundido", cor=(0.32, 0.33, 0.34), metalico=0.6, rugosidade=0.6))
m.aplicar_material(["Cabecote_A", "Cabecote_B"], m.material("Aluminio", pronto="aluminio"))
m.aplicar_material(["Tampa_Valvulas_A", "Tampa_Valvulas_B"], m.material("Tinta_Vermelha", cor=(0.55, 0.03, 0.02), metalico=0.2, rugosidade=0.3))
m.aplicar_material("Carter", m.material("Aco_Escuro", pronto="aco_escuro"))
# divide a carcaça em trás + frente (peças de verdade); a frente vai para V8/Carcaca_Frente
print("frente:", m.dividir_frente_tras(CARCACA, ate_y=173, col_frente="Carcaca_Frente", dentro_de="V8"))
```

**Etapa 4 — prova de que nada bate (com o motor animado), organização e salvar:**
```python
import mcp3d as m
FIXOS = [n for base in ("Bloco", "Cabecote_A", "Cabecote_B", "Tampa_Valvulas_A", "Tampa_Valvulas_B", "Carter")
         for n in (base, base + "_Frente")]
MOVEIS = [o for o in m.bpy.data.collections["V8"].all_objects if o.type == "MESH" and o.name not in FIXOS]
# nada que se move pode encostar na carcaça (trás + frente), em nenhum quadro da volta
m.encostos(MOVEIS, FIXOS, quadros=list(range(1, 49, 2)))
for c in m.bpy.data.collections["V8"].children:
    print(f"V8/{c.name}: {len(c.objects)}")
print("salvo:", m.salvar())
```

Esperado na etapa 4: `[encostos] 49 móveis × 12 fixos em 24 quadro(s): 0 encosto(s) → OK`.
Se o motor ainda não estiver animado, rode sem `quadros=` (checa só a posição atual).

Importante no `encostos`: separe **móveis** de **fixos**. Não use a coleção V8 inteira dos dois lados —
bloco e cabeçote encostam de propósito no deck, e as duas metades encostam uma na outra.

Vista explodida (opcional): afaste a frente sem mexer na de trás —
`m.mover([o for o in m.bpy.data.collections["Carcaca_Frente"].objects], dy=-180)` (e `dy=180` para voltar).


---

## 9. Acabamento de render do V8: detalhes, peças que faltam, materiais, chanfro e luz

Pré-requisito: V8 das receitas 7 + 8 (carcaça já em duas metades, motor animado).
Tudo numa função só, que pode ser rodada de novo (apaga os detalhes antigos e refaz, sem duplicar).
Leva uns 15–30 s.

```python
import mcp3d as m
m.acabamento_render_v8()      # detalhes + materiais + chanfro + luz + encostos + salvar
```

O que ela faz, em ordem (cada parte também existe sozinha):

| Etapa | Função | Resultado |
|---|---|---|
| Detalhes e peças novas | `detalhes_v8()` | juntas do cabeçote, flanges + 32 parafusos das tampas, aletas, tampa de óleo, nervuras e selos de latão no bloco, flange + parafusos + nervuras + bujão do cárter, 8 velas, 2 coletores de escape, coletor de admissão com borboleta, tampa da distribuição, **polia** e **volante** (presos ao virabrequim: giram junto) |
| Materiais | `materiais_v8()` | materiais procedurais (`MATERIAIS_RENDER`): ferro fundido, alumínio fundido/usinado/polido, aço forjado/polido/zincado, tinta vermelha com verniz, tinta preta, escape queimado, latão, borracha, junta |
| Chanfro igual | `acabamento_uniforme()` | Bevel de 3 segmentos em tudo (0,3–1,5 mm conforme o tamanho; quem tinha maior mantém), normais endurecidas, suave com bordas vivas a 30° |
| Luz | `estudio()` | coleção "Estudio": 3 luzes de área, chão escuro e fundo cinza (não mexe na câmera) |

Onde as peças ficam:
- `V8/Detalhes` e `V8/Coletores` — metade de trás dos detalhes fixos;
- `V8/Carcaca_Frente` — metade da frente (o que atravessa y = 173 é dividido; o que está todo na frente vai inteiro);
- `V8/Virabrequim` — `Polia` e `Volante` (filhos do virabrequim).

Esperado: `[encostos] 51 móveis × 42 fixos …: 0 encosto(s) → OK` e uns 410 mil triângulos no V8.

Opções: `acabamento_render_v8(estudio_luz=False)` (sem luz), `conferir=False` (pula encostos),
`estudio(forca=1.5)` (luz mais forte). Para trocar um material: edite `REGRAS_MATERIAL_V8` ou use
`m.aplicar_material("Polia", m.material_render("aco_polido"))`.

Erro comum ao dividir peças de detalhe: peça feita de pedaços que se ATRAVESSAM (parafuso + arruela,
cano entrando no coletor) precisa de `dividir_frente_tras(..., sobrepostas=True)` — sem isso o boolean
some com pedaços inteiros. `detalhes_v8` já faz isso.


---

## 10. V8 biturbo completo na oficina

Pré-requisito: receitas 7 + 8 (motor animado, carcaça em duas metades). Uma chamada só, uns 20–40 s:

```python
import mcp3d as m
m.oficina_biturbo_v8()
```

| Parte | Função | Coleção no V8 |
|---|---|---|
| Carcaça v2 (bloco com camisas aparentes e ressaltos, cabeçotes chanfrados com alojamento das velas, tampas fundidas com letreiro, cárter com poço) | `refazer_carcaca_v2()` · `letreiro_tampas()` | Bloco / Cabecotes / Tampas_Valvulas / Carter |
| Escape indo para os turbos (com parafusos nas flanges) | `detalhes_v8(turbo=True)` | Detalhes / Coletores |
| Distribuidor + 8 cabos de vela, correia + bomba d'água + alternador, motor de arranque, filtro de óleo | `perifericos_v8()` | Perifericos |
| Radiador, mangueiras, termostato, ventoinha | `radiador_v8()` | Radiador |
| Câmbio: sino em cone com flange parafusada, caixa com nervuras, tampa lateral, torre de engate com coifa, interruptor de ré com chicote, rabeta com flange e coxim; dentro: embreagem, eixos, 5 pares de engrenagens, sincronizadores e garfos | `cambio_v8()` | Transmissao (metade de cima em Carcaca_Frente) |
| Biturbo na frente (estilo Banks), intercooler em cima, downpipes e ponteiras | `turbos_v8()` | Turbos |
| Comando de válvulas (16 cames com fase certa), engrenagens 21:42 e corrente de distribuição, tuchos, varetas, balancins e válvulas com mola | `comando_valvulas_v8()` | Trem_Valvulas |
| Paredes e capas de mancal com parafusos, bomba de óleo com pescador | `mancais_bomba_oleo_v8()` | Bloco |
| Bicos injetores e flautas de combustível | `injetores_v8()` | Admissao |
| Chama da combustão em cada cilindro + luz laranja | `chamas_v8()` | Combustao |
| Oficina realista: paredes de bloco, porta de enrolar, vigas, elevador, guincho de motor, compressor, extintor, faixas no chão, bancada, armário, estante, pneus, tambor, cavalete com mãos-francesas e rodízios | `oficina()` | Oficina (fora do V8) |

O que gira, e como: polias, ventoinha, engrenagens, eixos e rotores dos turbos usam `girar_com(obj, razao)`
(DRIVER na rotação do virabrequim). Engrenagens: razão = −dentes_motora/dentes_movida, e a fase é acertada
por `_engrenagem_em_fase` (dente de uma no vão da outra). Embreagem, polia e volante são filhos do virabrequim.

Esperado: `[encostos] … 0 encosto(s) → OK`. A oficina esconde a coleção Estudio (luz da receita 9).

Dica de boolean (aprendida aqui): peças com faces no MESMO plano (fundo da carcaça = fundo do trilho, topo do
gomo = deck) deixam arestas abertas. Afaste 0,3–0,6 mm. Para muitas uniões, `_resolver` junta tudo e faz um
boolean só com auto-interseção.

**Trem de válvulas (receita 10):** `VALV` guarda a geometria (comando em z = 262, cames com raio base 24 e
levante 7, válvulas a ±24 mm do cilindro) e o **PMS de explosão** de cada cilindro (virabrequim plano:
B1 45°, A2 135°, B2 225°, A1 315°, B4 405°, A3 495°, B3 585°, A4 675°). Pico do escape 255° e da admissão
470° depois do PMS; o came gira a metade, então o bico do came = ângulo da bancada − pico/2.
As peças móveis só trabalham depois de `anim3d.animar_valvulas_v8()` (o vídeo já chama).
Confira com `anim3d.conferir_valvulas_v8()` (válvula × pistão, tucho × came).
