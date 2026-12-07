---
name: datafrontier-blender
version: "1.0"
description: Use para criar, ajustar, conferir ou exportar peças 3D do jogo Data Frontier Kepra-7 no Blender (ferramentas mcp__blender__) — baú de armazenamento, máquinas, esteiras, racks — no estilo industrial low poly, com as regras do jogo (grid de 1 m, pivô na base, materiais Estrutura/Stratyon/Seguranca, portas de esteira a 0,08 m) e export FBX para a Unity.
---

# Data Frontier: Kepra-7 — peças no Blender (pelo MCP)

Você está no computador do Rafael ("Dev") com o Blender aberto e conectado pelo MCP for Blender.
**Você faz o trabalho**: chama `mcp__blender__execute_blender_code` você mesmo. Não peça para o Dev modelar.

As regras do jogo e as peças prontas estão em `scripts/datafrontier.py`. Peças que já existem:
**chame a função** — não modele na mão.

## Regras de toda peça (o script garante; `conferir()` checa)

| Regra | Valor |
|---|---|
| Unidade | 1 unidade = 1 m |
| Pegada | a base ocupa quadrados INTEIROS do grid (1×1, 2×1, 2×2…) |
| Pivô | centro da BASE: (0, 0, 0), fundo em z = 0 |
| Transformações | escala (1,1,1) e rotação (0,0,0) aplicadas |
| Materiais | `Estrutura` (cinza metálico) · `Stratyon` (azul ciano, detalhes, brilho leve) · `Seguranca` (listras amarelo/preto, áreas de risco) |
| Esteira | entradas/saídas no MEIO dos lados, superfície a **0,08 m**; a moldura fica dentro do quadrado do grid |
| Low poly | até 500 triângulos por peça (padrão); faces retas, sem subdivisão |
| Direção | +Y = SAÍDA (frente) · −Y = entrada |
| Objeto | uma malha só por peça, com os 3 materiais em slots |

## Passo 0 — carregar (toda chamada começa assim)

```python
import importlib.util, os
p = os.path.expanduser("~/.claude/skills/datafrontier-blender/scripts/datafrontier.py")
spec = importlib.util.spec_from_file_location("datafrontier", p)
df = importlib.util.module_from_spec(spec); spec.loader.exec_module(df)
```
Use `import importlib.util` (com `.util`) e mande o código no campo **`code`** da ferramenta.

## Peças prontas

| Peça | Chamada | Tamanho | Triângulos |
|---|---|---|---|
| Baú de armazenamento | `print(df.bau())` | 1 × 1 × 1 m | 344 |

Opções do baú: `df.bau(entradas=("-Y", "-X"), saidas=("+Y",))` — lados `+Y`, `-Y`, `+X`, `-X`.
Cada função já devolve a tabela de conferência.

## Conferir e exportar

```python
print(df.conferir("Bau_Armazenamento"))      # tabela ✅/❌ — só lê, não muda nada
print(df.exportar_fbx("Bau_Armazenamento", r"C:\caminho\DataFrontier-Lab\Assets\Modelos"))
print(df.salvar())
```
O export salva `Bau_Armazenamento.fbx` + `seguranca_listras.png` na mesma pasta. Exportando direto
em `Assets/Modelos` do projeto, a Unity importa sozinha. Se as listras não aparecerem na Unity,
arraste `seguranca_listras.png` para o campo Base Map do material `Seguranca`.

## Peça NOVA (que ainda não existe no script)

Monte com a classe `Montagem` (caixas low poly numa malha só), seguindo o modelo da função `bau()`:

```python
m = df.Montagem()
M = df.materiais()
m.caixa((1.0, 2.0, 0.06), (0, 0, 0.03), "Estrutura")                 # (tam x,y,z), (centro), material
m.caixa((0.9, 0.9, 0.10), (0, 0, 0.5), "Estrutura", chanfro=0.03)    # chanfro nas arestas de cima
df.porta_esteira(m, "+Y", "saida", 1.0)       # meia-largura da peça no eixo daquele lado (2 m → 1.0)
o = m.finalizar("Minha_Peca", df._colecao(), M)
print(df.conferir(o.name))
```
Regras para peça nova: pegada inteira, tudo apoiado em z ≥ 0, detalhes em `Stratyon`, faixas de
risco (bordas de máquina, portas de esteira) em `Seguranca`. Confira antes de dizer que terminou.

## Regras de ouro
1. Uma peça por chamada; mostre a tabela do `conferir()` ao Dev.
2. Duas falhas iguais = pare e mostre o erro exato.
3. Não apague nada fora da coleção `DataFrontier_Pecas` (a função da peça só troca o objeto de mesmo nome).
4. Se `bpy.data.filepath` estiver vazio, peça ao Dev para salvar o .blend antes.
