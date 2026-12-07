---
name: blender-mcp-modelagem
version: "1.7.1"
description: Use sempre que for modelar, editar, montar, medir ou conferir objetos 3D no Blender pelas ferramentas mcp__blender__ (MCP for Blender) — peças mecânicas, motores, engrenagens, parafusos, caixas, cenas em escala real. Traz biblioteca pronta (mcp3d), fluxo em etapas, receitas testadas e erros comuns.
---

# Modelagem 3D no Blender pelo MCP

Você está no computador do usuário com o Blender aberto e conectado pelo MCP for Blender.
Você **faz o trabalho**: chama `mcp__blender__execute_blender_code` e as outras ferramentas
`mcp__blender__*` você mesmo. Nunca peça para o usuário copiar e rodar código.

Arquivos desta skill (leia quando precisar):
- `scripts/mcp3d.py` — biblioteca de funções (medidas em **mm**). Carregada no Blender na Etapa 0.
- `references/receitas.md` — receitas testadas (pistão+biela, parafuso, flange, engrenagens, caixa, **motor V8 completo**, **bloco/cabeçotes/cárter em duas metades**, **acabamento de render do V8**, **V8 biturbo na oficina**) + método para peças novas.
- `references/erros-comuns.md` — o que fazer quando der erro ou o resultado não bater.

---

## Regras de ouro

1. **Não reabra o arquivo.** Se o pedido citar um `.blend`, confira com `m.ja_esta_aberto(caminho)`.
   Se já estiver aberto, trabalhe nele. Reabrir carrega a última versão salva e perde o resto.
2. **Não apague nada que você não criou nesta tarefa.** Para tirar da frente: `m.esconder(...)`.
3. **Tudo em milímetros** com a mcp3d. (`obj.location` direto do bpy é em metros — evite.)
4. **Uma etapa por chamada** de `execute_blender_code`: uma peça, ou uma operação grande.
5. **Confira com números depois de cada peça**: `m.conferir(...)` / `m.relatorio(...)`. Foto não é conferência.
6. **Não gire uma peça para disfarçar formato errado.** Se ficou torta, refaça com o `eixo` certo.
7. **No máximo UMA foto** (`mcp__blender__look`), no fim, e só se o usuário pediu. Cada foto custa milhares de tokens.
8. **Não crie arquivos extras** (renders .png etc.) se não foi pedido. Salve só o `.blend` (`m.salvar()`).
9. **Duas falhas iguais = pare de repetir.** Mostre o erro exato, consulte `references/erros-comuns.md`, mude o método.
10. **Relatório final honesto**: tabela "pedido × feito" com os números do `conferir`. Toda diferença aparece.

---

## Fluxo de trabalho

### Etapa 0 — Preparar (sempre, uma vez por sessão do Blender)

Carregue a biblioteca direto do arquivo da skill (o Blender lê do disco; não copie o código):

```python
import sys, os, importlib.util
p = os.path.expanduser("~/.claude/skills/blender-mcp-modelagem/scripts/mcp3d.py")
# se a skill estiver em outra pasta, use o "Base directory" mostrado ao carregar a skill + "/scripts/mcp3d.py"
spec = importlib.util.spec_from_file_location("mcp3d", p)
mod = importlib.util.module_from_spec(spec); sys.modules["mcp3d"] = mod; spec.loader.exec_module(mod)
import mcp3d as m
print(m.ajuda())
print("arquivo aberto:", m.arquivo_aberto())
m.relatorio()
```

Se der `FileNotFoundError`, troque o caminho `p` pelo da pasta da skill. Se mais tarde aparecer
`No module named 'mcp3d'`, o Blender foi reiniciado: rode a Etapa 0 de novo.

### Etapa 1 — Planejar em texto (antes de qualquer código)

Escreva para o usuário uma tabela curta: peça · forma · medidas (mm) · eixo · centro.
Defina um **ponto de referência** (ex.: centro do pino) e calcule as outras posições a partir dele.

### Etapa 2 — Modelar, uma peça por chamada

```python
import mcp3d as m
m.cilindro("Pistao", 86, 60, centro=(0, 0, 200), col="Motor")
m.furo("Pistao", 22, 100, centro=(0, 0, 200), eixo="X")
m.conferir("Pistao", x=86, y=86, z=60)
```

### Etapa 3 — Acabamento (depois de TODOS os booleans)

`m.bevel(obj, largura_mm)` → `m.suavizar(obj)` → `m.aplicar_material(objs, m.material("Nome", pronto="aluminio"))`.
Materiais prontos: aluminio, aco, aco_escuro, ferro_cinza, cobre, latao, borracha, plastico_preto, plastico_branco, madeira, vidro.

### Etapa 4 — Posicionar e enquadrar

`m.mover(...)`, `m.posicionar(...)`, `m.origem_em(...)`; câmera: `m.enquadrar_camera("NomeDaColeção")`.

### Etapa 5 — Conferir tudo, salvar e responder

```python
import mcp3d as m
m.relatorio("Motor")
ok = all([m.conferir("Pistao", x=86, z=60), m.conferir("Biela", x=22)])
print("TUDO OK" if ok else "HÁ DIFERENÇAS")
print("salvo:", m.salvar())
```

Resposta final ao usuário (copie os números do relatório):

| Peça | Pedido | Feito | OK? |
|---|---|---|---|
| Pistão | Ø86 × 60 | 85,94 × 60,0 | ✅ |
| Biela (espessura) | 22 | 22,0 | ✅ |

Diga também: o que ficou diferente e por quê, o que foi escondido/apagado, e se salvou.

---

## Referência rápida da mcp3d (medidas e posições em mm)

| Grupo | Funções |
|---|---|
| Criar | `cilindro(nome, diametro, altura, centro, eixo)` · `tubo(nome, d_ext, d_int, altura, centro, eixo)` · `caixa(nome, x, y, z, centro)` · `esfera(nome, d, centro)` · `torus(nome, d_central, d_tubo, centro, eixo)` · `prisma_hexagonal(nome, entre_faces, altura, centro, eixo)` · `perfil_extrudado(nome, pontos, espessura, centro, plano)` · `engrenagem(nome, dentes, modulo, espessura, furo, centro, eixo)` · `posicoes_circulo(qtd, diametro, centro, plano)` |
| Operar | `boolean(alvo, cortador, "DIFFERENCE"/"UNION"/"INTERSECT")` · `furo(alvo, d, profundidade, centro, eixo)` · `juntar(nome, [objs])` · `apagar(obj)` · `esconder(*nomes)` · `mostrar(*nomes)` · `colecao(nome, dentro_de=)` · `mover_para_colecao(objs, nome, dentro_de=)` |
| Posição | `posicionar(obj, x, y, z)` · `mover(objs, dx, dy, dz)` · `girar(obj, x, y, z)` (graus) · `origem_em(obj, ponto)` |
| Acabar | `material(nome, cor, metalico, rugosidade, pronto)` · `aplicar_material(objs, mat)` · `bevel(obj, largura)` · `suavizar(obj)` |
| Conferir | `medidas(obj)` · `relatorio(coleção ou lista)` · `conferir(obj, x=, y=, z=)` · `distancia(a, b)` |
| Arquivo | `arquivo_aberto()` · `ja_esta_aberto(caminho)` · `salvar()` · `enquadrar_camera(alvos)` · `motor_render("EEVEE")` |
| Motor | `pistao_completo(prefixo, col)` · `biela_completa(nome, col)` · `virabrequim(nome, col, angulos_moentes)` · `centros_moentes(angulos)` · `montar_cilindro(pecas, biela, centro_moente, angulo_cilindro, centro_vira)` · `esconder_colecao(nome)` — ver receita 7 |
| Carcaça | `bloco_motor_v(col, ys_a, ys_b)` · `cabecotes_v(col, ys_a, ys_b)` · `carter(col, ys_a, ys_b)` · `dividir_frente_tras(alvos, ate_y)` · `encostos(moveis, fixos, quadros)` — ver receita 8 |
| Render | `acabamento_render_v8()` · `detalhes_v8()` · `materiais_v8()` · `material_render(tipo)` · `acabamento_uniforme()` · `estudio()` · `tubo_curvo(nome, pontos, d)` — ver receita 9 |
| Oficina | `oficina_biturbo_v8()` · `perifericos_v8()` · `radiador_v8()` · `cambio_v8()` · `turbos_v8()` · `comando_valvulas_v8()` · `mancais_bomba_oleo_v8()` · `injetores_v8()` · `chamas_v8()` · `oficina()` · `girar_com(obj, razao)` — ver receita 10 |

Todas as funções de criação aceitam `col="NomeDaColeção"`. Criar de novo um objeto com o mesmo nome
**na mesma coleção** substitui o antigo (bom para refazer uma peça).

---

## Eixos — como não errar a orientação

- `eixo` = direção do **comprimento/altura** da peça. Cilindro em pé: `eixo="Z"`. Pino deitado de lado: `eixo="X"`.
- `perfil_extrudado(plano=...)`: `"YZ"` desenha (y, z) e dá espessura em X; `"XZ"` desenha (x, z) com espessura em Y; `"XY"` desenha (x, y) com espessura em Z.
- Peça que gira num pino (biela, alavanca, porta): desenhe no plano **perpendicular** ao pino e use `origem_em` no centro do pino.
- Z para cima. A frente da câmera padrão olha de −Y para +Y.

## Dicas de boolean (onde mais dá erro)

- Cortador **passa** 0,05–0,1 mm da face que vai cortar.
- Duas peças unidas **não** podem ter faces exatamente no mesmo plano: deixe uma 0,1–0,2 mm diferente.
- Faça todos os booleans **antes** do bevel.
- Muitos furos iguais: um `furo()` por posição de `posicoes_circulo()`.

## Motores com vários cilindros

Nunca calcule à mão a posição dos pistões nem o ângulo das bielas: use `virabrequim` + `montar_cilindro`
(receita 7). Ela devolve `erro_no_moente` — tem que dar ~0. Cada chamada do MCP começa vazia: recalcule os
centros com `centros_moentes(...)` em vez de tentar reaproveitar variáveis da etapa anterior.

## Peças que se movem dentro de outras

Antes de dizer que uma montagem com partes móveis está pronta, prove com `encostos(moveis, fixos, quadros=...)`
que nada bate em nenhum quadro. Zero encostos = OK; qualquer encosto = mostre ao usuário e corrija.

## Quando o pedido é grande

Divida em blocos e avise o usuário do plano: "1) bloco do motor 2) pistões 3) virabrequim…".
Termine e confira cada bloco antes de começar o próximo. Prefira entregar 3 peças certas a 10 erradas.
