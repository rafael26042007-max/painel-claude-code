---
name: v8-biturbo-blender
version: "1.0"
description: Use para o projeto do V8 biturbo na oficina no Blender (ferramentas mcp__blender__) — acabamento de render do V8, periféricos, radiador, câmbio, turbos, trem de válvulas, cenário de oficina, vídeo vitrine para Reels com som e fumaça, e antes × depois. Precisa das skills gerais blender-mcp-modelagem e blender-mcp-animacao.
---

# Projeto: V8 biturbo na oficina (Blender pelo MCP)

Skill **de projeto**: guarda as partes do V8 biturbo que saíram das bibliotecas gerais (mcp3d 1.7.1 e
anim3d 1.5.1). As regras de trabalho (uma etapa por chamada, conferir com números, não reabrir o
arquivo, no máximo uma foto, relatório honesto) são as das skills gerais
**blender-mcp-modelagem** e **blender-mcp-animacao**: leia e siga as duas.

Arquivos desta skill:
- `scripts/v8_modelagem.py` — acabamento de render, periféricos, radiador, câmbio, turbos, carcaça v2,
  comando de válvulas, mancais, injetores, chamas e oficina (medidas em **mm**).
- `scripts/v8_animacao.py` — vídeo vitrine (Reels), som de V8, fumaça, câmera na mão, válvulas animadas,
  antes × depois.
- `references/receitas.md` — receitas 1 a 4 do projeto.

O V8 base (pistões, bielas, virabrequim e carcaça em duas metades) vem das receitas 7 e 8 da
skill **blender-mcp-modelagem**. Faça essas primeiro.

---

## Etapa 0 — Carregar as 4 bibliotecas (uma vez por sessão do Blender)

As gerais primeiro; os módulos do V8 dependem delas.

```python
import sys, os, importlib.util
base = os.path.expanduser("~/.claude/skills")
# se as skills estiverem em outra pasta, use o "Base directory" mostrado ao carregar cada skill
arquivos = [
    ("mcp3d",        f"{base}/blender-mcp-modelagem/scripts/mcp3d.py"),
    ("anim3d",       f"{base}/blender-mcp-animacao/scripts/anim3d.py"),
    ("v8_modelagem", f"{base}/v8-biturbo-blender/scripts/v8_modelagem.py"),
    ("v8_animacao",  f"{base}/v8-biturbo-blender/scripts/v8_animacao.py"),
]
for nome, p in arquivos:
    spec = importlib.util.spec_from_file_location(nome, p)
    mod = importlib.util.module_from_spec(spec); sys.modules[nome] = mod; spec.loader.exec_module(mod)
import mcp3d as m, anim3d as a, v8_modelagem as v8, v8_animacao as va
print(v8.ajuda()); print(va.ajuda())
```

Nas chamadas seguintes: `import mcp3d as m, anim3d as a, v8_modelagem as v8, v8_animacao as va`.
Funções gerais vêm de `m`/`a` (`m.cilindro`, `a.chave`…); as do projeto vêm de `v8`/`va`.
Se aparecer `No module named ...`, o Blender foi reiniciado: rode a Etapa 0 de novo.

---

## Referência rápida

| Grupo | Funções |
|---|---|
| Render (`v8`) | `acabamento_render_v8()` · `detalhes_v8()` · `materiais_v8()` · `material_render(tipo)` · `acabamento_uniforme()` · `estudio()` · `tubo_curvo(nome, pontos, d)` — receita 1 |
| Oficina (`v8`) | `oficina_biturbo_v8()` · `perifericos_v8()` · `radiador_v8()` · `cambio_v8()` · `turbos_v8()` · `comando_valvulas_v8()` · `mancais_bomba_oleo_v8()` · `injetores_v8()` · `chamas_v8()` · `oficina()` · `girar_com(obj, razao)` — receita 2 |
| Vídeo (`va`) | `video_vitrine_v8(formato="reels")` · `animar_motor_rpm(cilindros, segundos)` · `som_motor_v8(wav, segundos)` · `fumaca_escape(pontas, segundos)` · `animar_valvulas_v8()` · `conferir_valvulas_v8()` — receita 3 |
| Antes × depois (`va`) | `antes_e_depois(inicio_s, fim_s)` · `antes_e_depois_desligar()` — receita 4 |

## Antes de renderizar

Render de vídeo leva minutos: só faça se o usuário pedir, e avise antes. Peça para fechar programas
pesados (Ollama, jogos) e renderizar com Ctrl+F12. Detalhes na receita 3.
