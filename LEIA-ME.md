# Painel Claude Code

App de desktop (janela própria, sem navegador) para usar o Claude Code instalado no seu PC
e gerenciar skills.

## Como abrir

**Windows:** clique duas vezes em `Abrir Painel.bat`.
Na primeira vez ele instala o PySide6 sozinho.

**Linux:** `./abrir-painel.sh`

Ou pelo terminal: `py -m pip install PySide6` e depois `py app.py`.

Precisa de: Python 3.9+ e o Claude Code instalado (o comando `claude` precisa funcionar no terminal).

## Ollama

Por padrão o app usa a conexão **Ollama (local)** com o modelo `gemma4:26b`. Ele define
as mesmas variáveis que o `ollama launch claude` define:

```
ANTHROPIC_BASE_URL=http://localhost:11434
ANTHROPIC_AUTH_TOKEN=ollama
ANTHROPIC_API_KEY=""
```

A lista de modelos é lida do próprio Ollama, então os modelos que você baixou aparecem para escolher.
Deixe o Ollama aberto. Para usar a conta da Anthropic, troque **Conexão** para “Conta Anthropic”.

## As abas

| Aba | O que faz |
|---|---|
| Chat | Conversa com o Claude Code numa pasta de trabalho. Continua a mesma sessão até você clicar em “Nova conversa”. Comece a mensagem com `/nome-da-skill` para chamar uma skill. |
| Skills | Lista (com a versão de cada uma), cria, edita e apaga skills pessoais (`~/.claude/skills`) ou do projeto (`<pasta>/.claude/skills`). O botão **🔄 Atualizar skills** compara com as skills deste repositório: instala as gerais novas e atualiza as que você já tem. |
| Instalar | Modelos prontos (Blender, Three.js, OpenSCAD, Unity…), gerar skill nova com o Claude Code, instalar do GitHub ou de um `.zip`/`.skill`. |
| Plugins | Roda `claude plugin …` (ex.: `marketplace add anthropics/skills`). |

## Permissões

No chat, o Claude Code roda em modo não-interativo (`claude -p`), então ele **não consegue perguntar**
se pode usar uma ferramenta. Por isso existe o seletor de modo:

- **Automático**: um classificador decide (padrão do app, igual ao “auto mode” do seu terminal).
- **Aceitar edições**: edita arquivos da pasta sem perguntar; comandos de terminal ainda são negados.
- **Pedir permissão / Nunca perguntar**: tudo que precisaria de aprovação é negado.
- **Só planejar**: só lê e planeja.
- **Liberar tudo**: faz qualquer coisa sem perguntar. Use só em pasta de teste.

Quando algo é negado aparece “⚠ Permissão negada” na conversa.

## Arquivos

| Arquivo | Papel |
|---|---|
| `app.py` | A janela (PySide6/Qt) |
| `nucleo.py` | Fala com o Claude Code e mexe nas pastas de skills (só biblioteca padrão) |
| `modelos.py` | Skills prontas. Para adicionar outra, inclua um item na lista `MODELOS` |

A configuração (pasta, conexão, modelo, modo) fica em `~/.painel-claude-code.json`.


## Skills deste repositório

| Pasta | O que tem |
|---|---|
| `skills/` | Skills **gerais**, para qualquer pessoa e qualquer projeto: `blender-mcp-modelagem` (modelar no Blender pelo MCP) e `blender-mcp-animacao` (animar, gerar vídeo e exportar) e `ver-videos` (o Claude assiste vídeos do YouTube, Instagram, TikTok etc.: quadros + fala). |
| `skills-projetos/` | Skills de **projetos específicos**: `v8-biturbo-blender`, `amargedom-blender`, `datafrontier-blender`, `kepra7-relevo`, `kepra7-erosao`, `kepra7-composicao`. O “🔄 Atualizar skills” só atualiza estas se você já tiver instalado; para instalar, use a aba Instalar com o link da pasta (ex.: `…/tree/main/skills-projetos/v8-biturbo-blender`). |

## Versão das skills

Cada `SKILL.md` deste repositório tem uma linha `version: "x.y.z"` no cabeçalho. Ao mudar uma skill, **aumente essa versão** — é assim que o botão “🔄 Atualizar skills” do Painel percebe que tem coisa nova.
