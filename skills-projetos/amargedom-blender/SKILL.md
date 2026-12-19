---
name: amargedom-blender
version: "1.3"
description: Use para modelar, refazer, ajustar ou renderizar no Blender (ferramentas mcp__blender__) a limusine fictícia AMARGEDOM e a rua de paralelepípedo à noite. O carro inteiro já está pronto em código (scripts/amargedom.py) — chame as funções, não modele na mão.
---

# AMARGEDOM no Blender (pelo MCP)

Você está no computador do usuário com o Blender aberto e conectado pelo MCP for Blender.
Você **faz o trabalho**: chama `mcp__blender__execute_blender_code` você mesmo.

**O carro inteiro já está escrito em `scripts/amargedom.py`.** Não desenhe carroceria, rodas ou
grade com caixas na mão — isso já foi testado e sai errado. Seu trabalho é **carregar o script e
chamar as funções**, uma etapa por chamada, e conferir o relatório.

Tudo em **metros**. +Y = frente do carro, +X = lado direito, Z = altura, chão em Z = 0.

---

## Regras de ouro

1. A ferramenta `mcp__blender__execute_blender_code` recebe o código no campo **`code`** (não `command`).
2. Use `import importlib.util` (não só `import importlib`) para carregar o script.
3. **Não reabra o .blend.** Trabalhe no arquivo que já está aberto.
4. **Não apague nada que o script não criou.** Cada etapa só limpa a coleção dela.
5. **Uma etapa por chamada** (`a.carroceria()`, depois `a.frente()`…). Se der timeout, a próxima chamada continua da etapa seguinte.
6. **Duas falhas iguais = pare.** Mostre o erro exato ao usuário; não fique repetindo.
7. **Render só se o usuário pedir** — demora minutos e pesa na placa de vídeo.
8. Relatório final: copie as linhas que as funções devolvem (tamanhos em metros). Não invente números.

---

## Passo 0 — carregar o script (toda chamada começa assim)

```python
import importlib.util, os
p = os.path.expanduser("~/.claude/skills/amargedom-blender/scripts/amargedom.py")
spec = importlib.util.spec_from_file_location("amargedom", p)
a = importlib.util.module_from_spec(spec); spec.loader.exec_module(a)
```

Se `bpy.data.filepath` estiver vazio, avise o usuário para salvar o arquivo (File → Save As) antes.

## Passo 1 — construir (uma chamada por linha; cada uma devolve um relatório)

| Etapa | Chamada | O que faz | Coleção |
|---|---|---|---|
| 0 | `print(a.apagar_padrao())` | tira o cubo, a câmera e a luz de fábrica | — |
| 1 | `print(a.carroceria()); print(a.salvar())` | perfil lateral extrudado com quinas arredondadas, cabine que afina para cima (tumblehome), para-lamas **esculpidos** (seção varrida no arco), capô com centro levantado e friso, vinco no ombro, lanternas verticais, para-lamas alargados, **portas de verdade** (frente + **suicida**, com dobradiça), 3 vidros por lado com moldura, para-brisa, frestas, maçanetas, frisos, retrovisores, lanternas, nome na traseira | `AMARGEDOM_Carroceria` |
| 2 | `print(a.frente()); print(a.salvar())` | cápsulas arredondadas dos faróis, grade alta com topo em frontão e 21 aletas, ornamento ORIGINAL (asas + "A"), 4 faróis com anel de LED, para-choque com 7 telas e cantos dobrando para a lateral | `AMARGEDOM_Frente` |
| 3 | `print(a.rodas()); print(a.salvar())` | 4 rodas com 48 raios de arame, faixa branca, calota; cada roda tem um Empty `Roda_DE/DD/TE/TD` no eixo (gira em X) | `AMARGEDOM_Rodas` |
| 4 | `print(a.turbos()); print(a.salvar())` | 4 tubos cromados por lado com brilho azul + entrada de ar com tela | `AMARGEDOM_Turbos` |
| 6 | `print(a.cenario()); print(a.salvar())` | rua de paralelepípedo, meio-fio, calçada, grama, muro, 4 casas com janela acesa, árvores, 2 postes (luz quente perto, fria longe), fios | `Rua` |
| 7 | `print(a.luz_camera("EEVEE")); print(a.salvar())` | céu noturno, luzes de reflexo, câmera 1080×1350 (4:5, Instagram) | `Luz_Camera` |

Atalho (tudo de uma vez — use só com modelo rápido): `print(a.construir())`.
Os materiais (etapa 5) são criados automaticamente pelas etapas.

## Passo 2 — conferir

```python
print(a.relatorio())   # carro inteiro: deve dar ~2,6 x 6,8 x 1,50 m, de z=0,000 até z=1,500
```

Medidas esperadas por coleção (v1.2): carroceria ~2,57 × 6,59 × 1,44 m, 83 objetos (z de 0,06 a 1,50) ·
frente ~2,48 × 0,58 m, 71 objetos · rodas ~2,44 × 5,05 × 0,75 m (z de 0 a 0,75) · turbos ~2,76 m de largura, z de 0,42 a 0,81.

## Ajustes (mude a medida e rode a etapa de novo)

```python
a.P["largura"] = 2.6          # carro mais largo
a.P["vao_livre"] = 0.10       # menos rebaixado
a.P["nome"] = "AMARGEDOM"     # texto da traseira
print(a.carroceria()); print(a.frente()); print(a.rodas()); print(a.turbos())
```

Medidas em `a.P`: comprimento, largura, altura, entre_eixos, vao_livre, linha_cintura,
largura_cabine, raio_roda, largura_pneu, raio_arco, nome. Depois de mudar largura/entre-eixos,
refaça **1, 2, 3 e 4** (elas dependem umas das outras).

## Portas (porta suicida)

Cada lado tem 2 portas que abrem de verdade, cada uma presa num Empty de dobradiça:

| Porta | Dobradiça (Empty) | Abre |
|---|---|---|
| da frente | `Dobradica_Frente_Dir` / `_Esq` — na **frente** da porta | normal |
| **suicida** (de trás) | `Dobradica_Suicida_Dir` / `_Esq` — **atrás** da porta | ao contrário, para trás |

As duas se encontram na fresta do meio, com as maçanetas juntas. A 3ª janela é fixa.
O vidro, a moldura, o friso e a maçaneta de cada porta vão junto quando ela abre.

```python
print(a.abrir_portas(70))                         # abre as 4
print(a.abrir_portas(70, quais=("Suicida",)))     # só as suicidas
print(a.abrir_portas(0))                          # fecha
print(a.abrir_portas(70, animar=True, quadro=1, duracao=36))   # animação abrindo
```
Para abrir na mão no Blender: selecione o Empty `Dobradica_...` e gire em **Z**.

## Exportar para jogo (Unity)

```python
print(a.exportar_unity(r"C:\caminho\do\projeto_unity\Assets\Carros\AMARGEDOM.fbx"))
```
Gera um FBX só do carro (sem a rua), com escala 1 unidade = 1 m e a frente no +Z da Unity:

| Objeto no FBX | Origem (pivô) | Para que serve na Unity |
|---|---|---|
| `AMARGEDOM` | chão, centro do carro | raiz do prefab (Rigidbody vai aqui) |
| `AMG_Corpo` | igual à raiz | carroceria + frente + turbos numa malha só (~24 mil triângulos) |
| `AMG_Porta_Frente_Dir/Esq`, `AMG_Porta_Suicida_Dir/Esq` | na dobradiça | abrir girando em **Y** |
| `AMG_Roda_DE/DD/TE/TD` | centro do eixo | girar a roda / alinhar com o WheelCollider |

Total ~46 mil triângulos (bom para o carro do jogador; para trânsito com muitos carros, use poucos AMARGEDOM ou um LOD).
As portas saem FECHADAS mesmo se estiverem abertas no Blender. A faixa branca do pneu vira um material de verdade
(`AMG_Faixa_Branca`), porque o efeito do shader do Blender não vai para a Unity.
Se o carro aparecer de ré na Unity, exporte de novo com `girar_frente=False`.
Exportar direto na pasta `Assets` do projeto Unity faz a Unity importar sozinha.

## Extras

- Rodas girando (vídeo): `print(a.girar_rodas(voltas_por_segundo=2, quadros=120))`
- Render (só se pedido): `print(a.renderizar(r"C:\caminho\amargedom_render.png"))` — usa o motor da etapa 7.
  Com placa de 8 GB, feche a Unity e o Ollama antes; Cycles é mais bonito e mais lento: `a.luz_camera("CYCLES")`.

## Erros comuns

| Erro | Causa | O que fazer |
|---|---|---|
| `Field required … input_value={'command': …}` | campo errado na ferramenta | mande o código em `code` |
| `module 'importlib' has no attribute 'spec_from_file_location'` | faltou `.util` | `import importlib.util` |
| `StructRNA of type Object has been removed` | usou variável de objeto apagado | recarregue o script e chame a função de novo; não guarde objetos entre chamadas |
| `arquivo ainda sem nome` | .blend nunca foi salvo | peça ao usuário File → Save As |
| Carro escuro no render | faltam as luzes da etapa 7 | rode `a.luz_camera()` |
