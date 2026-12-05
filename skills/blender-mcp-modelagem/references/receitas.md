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
