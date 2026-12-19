"""
nucleo.py — a parte "sem tela" do Painel Claude Code.

Aqui fica tudo que conversa com o Claude Code instalado no computador
e que mexe nas pastas de skills. A janela (app.py) só chama estas funções.
Só usa a biblioteca padrão do Python.
"""

# ============================================================
# 1. IMPORTS E CONSTANTES
# ============================================================
import io
import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

SKILLS_PESSOAIS = Path.home() / ".claude" / "skills"
NOME_OK = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
SESSAO_OK = re.compile(r"^[A-Za-z0-9-]{1,100}$")
MODELO_OK = re.compile(r"^[A-Za-z0-9.:/_\-\[\]]{1,80}$")   # aceita "gemma4:26b"
MODOS = ["default", "acceptEdits", "auto", "plan", "dontAsk", "bypassPermissions"]
ESFORCOS = ["auto", "low", "medium", "high", "xhigh", "max"]   # "auto" = o app escolhe
LIMITE_DOWNLOAD = 200 * 1024 * 1024
WINDOWS = os.name == "nt"
ARQ_CONFIG = Path.home() / ".painel-claude-code.json"

# Configuração da conexão. "ollama" faz o mesmo que o `ollama launch claude`.
CONFIG_PADRAO = {
    "provedor": "ollama",                       # "ollama" ou "anthropic"
    "ollama_url": "http://localhost:11434",
    "modelo": "gemma4:26b",
    "cwd": str(Path.home()),
    "modo": "auto",
    "esforco": "auto",                          # força: o app escolhe conforme a mensagem
    "manter_carregado": True,                   # Ollama: aquece e mantém o modelo na memória
    "auto_atualizar": True,                     # confere atualização ao abrir
}


# ============================================================
# 1b. CONFIGURAÇÃO E VARIÁVEIS DE AMBIENTE
# ============================================================
def carregar_config():
    cfg = dict(CONFIG_PADRAO)
    try:
        cfg.update(json.loads(ARQ_CONFIG.read_text(encoding="utf-8")))
    except Exception:  # noqa: BLE001
        pass
    return cfg


def salvar_config(cfg):
    try:
        ARQ_CONFIG.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass  # não conseguir salvar a config não pode travar o app


def _path_atualizado():
    """
    Windows: monta o PATH lendo o registro AGORA (sistema + usuário), mais as pastas onde
    o Claude Code e o uv costumam ficar. Assim, um programa instalado depois que o Painel
    abriu (ex.: o uv, que traz o uvx dos MCPs) já é encontrado sem reabrir o app.
    """
    if not WINDOWS:
        return None
    import winreg
    partes = []
    for raiz, chave in ((winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                        (winreg.HKEY_CURRENT_USER, "Environment")):
        try:
            with winreg.OpenKey(raiz, chave) as k:
                valor, _ = winreg.QueryValueEx(k, "Path")
            partes += os.path.expandvars(valor).split(";")
        except OSError:
            pass
    partes += [str(Path.home() / ".local" / "bin"),
               os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links")]
    partes += os.environ.get("PATH", "").split(";")
    vistos, final = set(), []
    for p in partes:
        p = p.strip()
        if p and p.lower() not in vistos:
            vistos.add(p.lower())
            final.append(p)
    return ";".join(final)


def ambiente(cfg):
    """Variáveis de ambiente para rodar o `claude` (igual ao `ollama launch claude`)."""
    env = dict(os.environ)
    novo_path = _path_atualizado()
    if novo_path:
        env["PATH"] = novo_path
    if cfg.get("provedor") == "ollama":
        env["ANTHROPIC_BASE_URL"] = cfg.get("ollama_url") or "http://localhost:11434"
        env["ANTHROPIC_AUTH_TOKEN"] = "ollama"
        env["ANTHROPIC_API_KEY"] = ""
    return env


def modelos_ollama(url):
    """
    Lista os modelos instalados no Ollama (GET /api/tags).
    Devolve [(nome, descrição)], ex.: ("gemma4:26b", "17.0 GB · 26B").
    """
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/api/tags", timeout=4) as r:
            dados = json.loads(r.read().decode("utf-8"))
    except Exception:  # noqa: BLE001
        return []
    saida = []
    for m in dados.get("models", []):
        partes = []
        if m.get("size"):
            partes.append(f"{m['size'] / 1e9:.1f} GB")
        params = (m.get("details") or {}).get("parameter_size")
        if params:
            partes.append(params)
        if m["name"].endswith(":cloud") or "-cloud" in m["name"]:
            partes.append("nuvem")
        saida.append((m["name"], " · ".join(partes)))
    return sorted(saida)


# ------------------------------------------------------------
# Ollama: carregar, manter carregado e liberar o modelo
# ------------------------------------------------------------
def _ollama_post(url, rota, corpo, timeout=600):
    req = urllib.request.Request(url.rstrip("/") + rota, data=json.dumps(corpo).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def ollama_manter(url, modelo, tempo="30m"):
    """Carrega o modelo (se precisar) e pede para o Ollama mantê-lo na memória por 'tempo'.
    Sem 'prompt', o Ollama só carrega — não gera nada."""
    _ollama_post(url, "/api/generate", {"model": modelo, "keep_alive": tempo})


def ollama_liberar(url, modelo):
    """Tira o modelo da memória da placa de vídeo agora (keep_alive = 0)."""
    try:
        _ollama_post(url, "/api/generate", {"model": modelo, "keep_alive": 0}, timeout=10)
    except Exception:  # noqa: BLE001
        pass


def ollama_status(url):
    """O que está carregado agora (GET /api/ps): [{nome, gpu_pct, contexto}]."""
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/api/ps", timeout=4) as r:
            dados = json.loads(r.read().decode("utf-8"))
    except Exception:  # noqa: BLE001
        return None
    saida = []
    for m in dados.get("models", []):
        total, vram = m.get("size") or 0, m.get("size_vram") or 0
        saida.append({"nome": m.get("name", "?"),
                      "gpu_pct": round(100 * vram / total) if total else 0,
                      "contexto": m.get("context_length")})
    return saida


def aquecer(cfg):
    """
    Deixa o modelo pronto antes da sua primeira mensagem:
      1) carrega o modelo na memória e pede para mantê-lo por 30 min;
      2) manda uma mensagem curtinha pelo Claude Code, em segundo plano, para o Ollama
         já ler e guardar as instruções do Claude Code (que são o que mais demora).
    Devolve o tempo gasto em segundos.
    """
    import time as _t
    inicio = _t.monotonic()
    modelo = (cfg.get("modelo") or "").strip()
    if not modelo:
        raise ValueError("Escolha um modelo do Ollama.")
    ollama_manter(cfg.get("ollama_url") or "http://localhost:11434", modelo)
    c = dict(cfg, esforco_efetivo="low", modo="dontAsk")
    exe = ExecucaoClaude("Responda apenas: ok", c)
    for _ in exe.eventos():
        pass
    return _t.monotonic() - inicio


# Modelos da conta Anthropic: (o que vai no --model, descrição)
MODELOS_ANTHROPIC = [
    ("", "Padrão (o mesmo do terminal)"),
    ("opus", "Opus — o mais forte, para tarefas difíceis"),
    ("sonnet", "Sonnet — equilibrado"),
    ("haiku", "Haiku — o mais rápido e leve"),
    ("claude-opus-5-5", "Claude Opus 5.5 (nome completo)"),
    ("claude-sonnet-5-5", "Claude Sonnet 5.5 (nome completo)"),
    ("claude-haiku-5-5", "Claude Haiku 5.5 (nome completo)"),
]


# ============================================================
# 2. ACHAR O CLAUDE CODE
# ============================================================
def achar_claude():
    """Procura o executável 'claude' no PATH e em locais comuns de instalação."""
    achado = shutil.which("claude")
    if achado:
        return achado
    candidatos = [
        Path.home() / ".local" / "bin" / "claude",
        Path.home() / ".claude" / "local" / "claude",
        Path.home() / ".local" / "bin" / "claude.exe",
        Path(os.environ.get("APPDATA", "")) / "npm" / "claude.cmd",
    ]
    for c in candidatos:
        if c.is_file():
            return str(c)
    return None


def versao_claude(exe):
    try:
        r = subprocess.run([exe, "--version"], capture_output=True, text=True,
                           timeout=20, encoding="utf-8", errors="replace",
                           **_sem_janela())
        return (r.stdout or r.stderr).strip()
    except Exception as e:  # noqa: BLE001
        return f"erro: {e}"


def _sem_janela():
    """No Windows, evita abrir uma janela de terminal para cada comando."""
    if WINDOWS:
        return {"creationflags": subprocess.CREATE_NO_WINDOW}
    return {}


# ============================================================
# 2a. MCPs INSTALADOS (ex.: blender) E FERRAMENTAS LIBERADAS
# ============================================================
NOME_MCP_OK = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


def ler_mcps(cwd=None):
    """
    Nomes dos servidores MCP do Claude Code: os de usuário (claude mcp add --scope user)
    e os da pasta de trabalho, lidos de ~/.claude.json. Não liga nenhum servidor.
    """
    try:
        dados = json.loads((Path.home() / ".claude.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return []
    nomes = set((dados.get("mcpServers") or {}).keys())
    if cwd:
        projetos = dados.get("projects") or {}
        alvo = str(Path(cwd).expanduser().resolve())
        for caminho, proj in projetos.items():
            try:
                if str(Path(caminho).resolve()) == alvo:
                    nomes |= set((proj.get("mcpServers") or {}).keys())
            except Exception:  # noqa: BLE001
                pass
    return sorted(n for n in nomes if NOME_MCP_OK.match(n))


def opcoes_ferramentas(cfg):
    """
    Monta os argumentos para liberar os MCPs marcados no Painel:
      --allowedTools mcp__blender   → usa sem pedir permissão (o Painel não tem como perguntar)
      --append-system-prompt ...    → avisa o modelo (útil nos locais) que ele TEM essas ferramentas
    """
    nomes = [n for n in (cfg.get("ferramentas_liberadas") or []) if NOME_MCP_OK.match(n)]
    if not nomes:
        return []
    regras = ",".join(f"mcp__{n}" for n in nomes)
    lista = ", ".join(f"{n} (ferramentas mcp__{n}__*)" for n in nomes)
    aviso = (
        "IMPORTANTE: você está rodando no computador do usuário e TEM acesso direto a estas "
        f"ferramentas conectadas e liberadas: {lista}. Quando o pedido envolver esses programas, "
        "CHAME essas ferramentas você mesmo e faça o trabalho; não peça para o usuário copiar e "
        "rodar código, e não diga que está desconectado sem antes tentar chamar a ferramenta. "
        "Se uma ferramenta der erro, mostre a mensagem de erro exata."
    )
    return ["--allowedTools", regras, "--append-system-prompt", aviso]


# ============================================================
# 2b. FORÇA AUTOMÁTICA — escolhe o esforço olhando a mensagem
# ============================================================
_PALAVRAS_PESADAS = (
    "crie", "criar", "cria", "implemente", "implementar", "refatore", "refatorar", "corrija", "corrigir",
    "conserte", "depure", "debug", "bug", "erro", "exception", "traceback", "otimize", "otimizar",
    "analise", "analisar", "revise", "revisar", "arquitetura", "migre", "migrar", "teste", "testes",
    "projeto", "sistema", "banco de dados", "api", "passo a passo", "explique em detalhes", "modele",
    "modelar", "script", "função", "classe", "algoritmo", "deploy",
)
_EXTENSOES = re.compile(r"\.(py|js|ts|tsx|jsx|cs|c|cpp|h|java|html|css|json|sql|md|blend|scad|unity|bat|sh)\b", re.I)


def escolher_esforco(texto):
    """
    Regra simples (sem gastar o modelo):
      • baixa  → mensagem curta, sem código e sem pedido de trabalho ("opa", "valeu", "que horas são?")
      • alta   → tem bloco de código, caminho/arquivo, mensagem longa ou palavra de trabalho pesado
      • média  → o resto
    Devolve "low", "medium" ou "high".
    """
    t = (texto or "").strip().lower()
    pesado = any(p in t for p in _PALAVRAS_PESADAS)
    tem_codigo = "```" in t or "\n    " in t or bool(_EXTENSOES.search(t)) or "\\" in t or "/" in t
    if t.startswith("/"):            # chamou uma skill: deixa no médio pra cima
        return "high" if (pesado or len(t) > 200) else "medium"
    if tem_codigo or len(t) > 400 or t.count("\n") > 5 or (pesado and len(t) > 40):
        return "high"
    if len(t) <= 80 and not pesado:
        return "low"
    return "medium"


# ============================================================
# 3. CONVERSAR COM O CLAUDE CODE (streaming)
# ============================================================
class ExecucaoClaude:
    """
    Roda `claude -p` com saída em stream-json e entrega cada evento (dict)
    pelo método eventos(). A mensagem vai pela entrada padrão (stdin), então
    não há problema de aspas/acentos na linha de comando.
    """

    def __init__(self, prompt, cfg, sessao=None):
        cwd, modo, modelo = cfg.get("cwd"), cfg.get("modo", "default"), (cfg.get("modelo") or "").strip()
        exe = achar_claude()
        if not exe:
            raise RuntimeError("Não achei o comando 'claude'. Instale o Claude Code e reabra o app.")
        cwd = Path(cwd or Path.home()).expanduser()
        if not cwd.is_dir():
            raise RuntimeError(f"A pasta de trabalho não existe: {cwd}")
        if modo not in MODOS:
            raise RuntimeError("Modo de permissão inválido.")

        cmd = [exe, "-p", "--output-format", "stream-json", "--verbose",
               "--include-partial-messages", "--permission-mode", modo]
        if sessao:
            if not SESSAO_OK.match(sessao):
                raise RuntimeError("ID de sessão inválido.")
            cmd += ["--resume", sessao]
        if modelo:
            if not MODELO_OK.match(modelo):
                raise RuntimeError("Nome de modelo inválido.")
            cmd += ["--model", modelo]
        esforco = cfg.get("esforco_efetivo")          # já resolvido pela janela (auto -> low/medium/high)
        if esforco in ESFORCOS and esforco != "auto":
            cmd += ["--effort", esforco]
        cmd += opcoes_ferramentas(cfg)

        extra = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
                 if WINDOWS else {"start_new_session": True})
        self.proc = subprocess.Popen(cmd, cwd=str(cwd), env=ambiente(cfg), stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, **extra)
        self.prompt = prompt
        self.erros = []

    def eventos(self):
        import threading

        def ler_stderr():
            for linha in iter(self.proc.stderr.readline, b""):
                txt = linha.decode("utf-8", errors="replace").rstrip()
                if txt:
                    self.erros.append(txt)

        self.proc.stdin.write(self.prompt.encode("utf-8"))
        self.proc.stdin.close()
        threading.Thread(target=ler_stderr, daemon=True).start()

        for linha in iter(self.proc.stdout.readline, b""):
            txt = linha.decode("utf-8", errors="replace").strip()
            if not txt:
                continue
            try:
                yield json.loads(txt)
            except json.JSONDecodeError:
                yield {"type": "painel_texto", "texto": txt}
        codigo = self.proc.wait()
        yield {"type": "painel_fim", "codigo": codigo, "stderr": "\n".join(self.erros[-20:])}

    def parar(self):
        parar_processo(self.proc)


def parar_processo(proc, espera=5):
    """Pede para o Claude encerrar o turno (SIGINT) e, se não fechar em 'espera' s, derruba à força."""
    if proc.poll() is not None:
        return
    try:
        if WINDOWS:
            proc.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            os.killpg(proc.pid, signal.SIGINT)
        proc.wait(timeout=espera)
        return
    except Exception:  # noqa: BLE001
        pass
    # Derruba a ÁRVORE inteira. No Windows o `claude` roda um node.exe por baixo: matar só o
    # primeiro processo deixava o node vivo segurando a saída, e o Painel ficava em "Parando…".
    try:
        if WINDOWS:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True,
                           timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except Exception:  # noqa: BLE001
        try:
            proc.kill()
        except Exception:  # noqa: BLE001
            pass


# ============================================================
# 4. SKILLS — LER, LISTAR, SALVAR, APAGAR
# ============================================================
def pasta_skills(escopo, cwd=None):
    """'pessoal' = ~/.claude/skills  |  'projeto' = <pasta>/.claude/skills"""
    if escopo == "projeto":
        base = Path(cwd or "").expanduser()
        if not cwd or not base.is_dir():
            raise ValueError("Escolha uma pasta de projeto válida (campo 'Pasta de trabalho').")
        return base.resolve() / ".claude" / "skills"
    return SKILLS_PESSOAIS


def ler_frontmatter(texto):
    """Lê o cabeçalho YAML simples (chave: valor) do SKILL.md."""
    dados = {}
    if not texto.startswith("---"):
        return dados
    fim = texto.find("\n---", 3)
    if fim == -1:
        return dados
    linhas = texto[3:fim].strip("\n").splitlines()
    i = 0
    while i < len(linhas):
        m = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", linhas[i])
        if m:
            chave, valor = m.group(1), m.group(2).strip()
            if valor in (">", "|", ">-", "|-", ">+", "|+"):
                partes = []
                while i + 1 < len(linhas) and (linhas[i + 1].startswith((" ", "\t")) or not linhas[i + 1].strip()):
                    i += 1
                    partes.append(linhas[i].strip())
                valor = " ".join(p for p in partes if p)
            elif valor == "":
                # bloco aninhado simples (ex.: metadata:\n  version: "1.2") → chaves "metadata.version"
                while i + 1 < len(linhas) and linhas[i + 1].startswith((" ", "\t")):
                    i += 1
                    m2 = re.match(r"^\s+([A-Za-z0-9_-]+)\s*:\s*(.*)$", linhas[i])
                    if m2:
                        dados[f"{chave}.{m2.group(1)}"] = m2.group(2).strip().strip("\"'")
            dados[chave] = valor.strip("\"'")
        i += 1
    return dados


def versao_skill(fm):
    """Versão da skill: 'version:' no topo do SKILL.md (ou metadata.version). '' se não tiver."""
    return (fm.get("version") or fm.get("versao") or fm.get("metadata.version") or "").strip()


def _numeros_versao(v):
    """'1.7.1' -> (1, 7, 1). Sem versão -> (0,)."""
    try:
        return tuple(int(x) for x in (v or "0").strip().lstrip("v").split("."))
    except ValueError:
        return (0,)


def slug(texto):
    s = re.sub(r"[^a-z0-9-]+", "-", (texto or "").lower()).strip("-")
    return s[:64] or "skill"


def listar_skills(escopo, cwd=None):
    pasta = pasta_skills(escopo, cwd)
    saida = []
    if pasta.is_dir():
        for d in sorted(pasta.iterdir()):
            arq = d / "SKILL.md"
            if d.is_dir() and arq.is_file():
                fm = ler_frontmatter(arq.read_text(encoding="utf-8", errors="replace"))
                saida.append({
                    "pasta": d.name,
                    "nome": fm.get("name", d.name),
                    "descricao": fm.get("description", ""),
                    "versao": versao_skill(fm),
                    "arquivos": sum(1 for p in d.rglob("*") if p.is_file()),
                })
    return saida, pasta


def caminho_skill(escopo, cwd, nome):
    if not NOME_OK.match(nome or ""):
        raise ValueError("Nome inválido: use só letras minúsculas, números e hífen (ex.: blender-bpy).")
    return pasta_skills(escopo, cwd) / nome


def ler_skill(escopo, cwd, nome):
    d = caminho_skill(escopo, cwd, nome)
    return (d / "SKILL.md").read_text(encoding="utf-8", errors="replace")


def salvar_skill(escopo, cwd, nome, conteudo, sobrescrever=False):
    destino = caminho_skill(escopo, cwd, nome)
    if not (conteudo or "").strip():
        raise ValueError("O SKILL.md está vazio.")
    if destino.exists() and not sobrescrever:
        raise FileExistsError(f"A skill '{nome}' já existe.")
    destino.mkdir(parents=True, exist_ok=True)
    (destino / "SKILL.md").write_text(conteudo, encoding="utf-8")
    return destino


def apagar_skill(escopo, cwd, nome):
    destino = caminho_skill(escopo, cwd, nome)
    if not (destino / "SKILL.md").is_file():
        raise ValueError("Skill não encontrada.")
    shutil.rmtree(destino)


# ============================================================
# 5. INSTALAR SKILLS — .zip / .skill / GitHub
# ============================================================
def extrair_zip_seguro(dados, destino):
    """Extrai um .zip/.skill impedindo caminhos que saiam da pasta (zip slip)."""
    destino = Path(destino).resolve()
    with zipfile.ZipFile(io.BytesIO(dados)) as z:
        if sum(i.file_size for i in z.infolist()) > 500 * 1024 * 1024:
            raise ValueError("Arquivo descompactado grande demais.")
        for info in z.infolist():
            alvo = (destino / info.filename).resolve()
            if destino not in alvo.parents and alvo != destino:
                raise ValueError(f"Caminho suspeito no zip: {info.filename}")
            if info.is_dir():
                alvo.mkdir(parents=True, exist_ok=True)
            else:
                alvo.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, open(alvo, "wb") as dst:
                    shutil.copyfileobj(src, dst)


def achar_skills_em(pasta):
    """Acha todas as pastas que têm um SKILL.md dentro de 'pasta'."""
    pasta = Path(pasta)
    achadas = []
    for arq in sorted(pasta.rglob("SKILL.md")):
        # ignora pastas ocultas (.git, .github...), menos a .claude
        if any(p.startswith(".") and p != ".claude" for p in arq.relative_to(pasta).parts[:-1]):
            continue
        d = arq.parent
        fm = ler_frontmatter(arq.read_text(encoding="utf-8", errors="replace"))
        achadas.append({
            "id": str(d.relative_to(pasta)).replace("\\", "/"),
            "nome": slug(fm.get("name") or d.name),
            "tem_nome": bool(fm.get("name")),
            "descricao": fm.get("description", ""),
            "versao": versao_skill(fm),
        })
    return achadas


def copiar_skill(origem, destino_base, nome, sobrescrever=False):
    destino_base = Path(destino_base)
    destino = destino_base / nome
    if destino.exists():
        if not sobrescrever:
            raise FileExistsError(f"A skill '{nome}' já existe.")
        shutil.rmtree(destino)
    destino_base.mkdir(parents=True, exist_ok=True)
    shutil.copytree(origem, destino)
    return nome


def instalar_arquivo(caminho_arquivo, escopo, cwd=None, sobrescrever=False):
    """Instala todas as skills de um .zip ou .skill."""
    dados = Path(caminho_arquivo).read_bytes()
    base = pasta_skills(escopo, cwd)
    tmp = Path(tempfile.mkdtemp(prefix="painel-zip-"))
    try:
        extrair_zip_seguro(dados, tmp)
        achadas = achar_skills_em(tmp)
        if not achadas:
            raise ValueError("Nenhum SKILL.md dentro do arquivo.")
        instaladas = []
        for s in achadas:
            nome = s["nome"]
            if s["id"] == "." and not s["tem_nome"]:
                nome = slug(Path(caminho_arquivo).stem)  # sem 'name': usa o nome do arquivo
            instaladas.append(copiar_skill(tmp / s["id"], base, nome, sobrescrever))
        return instaladas
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


class VarreduraGitHub:
    """
    Baixa um repositório do GitHub (sem precisar de git) e lista as skills.
    Aceita:
      https://github.com/dono/repo
      https://github.com/dono/repo/tree/branch/caminho/da/skill
    """

    def __init__(self, url):
        p = urllib.parse.urlparse(url.strip())
        if p.netloc not in ("github.com", "www.github.com"):
            raise ValueError("Use um link do github.com.")
        partes = [x for x in p.path.split("/") if x]
        if len(partes) < 2:
            raise ValueError("Link incompleto. Ex.: https://github.com/dono/repo")
        dono, repo = partes[0], partes[1].removesuffix(".git")
        ref, sub = "HEAD", ""
        if len(partes) >= 4 and partes[2] in ("tree", "blob"):
            ref, sub = partes[3], "/".join(partes[4:])
            if sub.endswith("SKILL.md"):
                sub = sub[: -len("SKILL.md")].rstrip("/")

        zip_url = f"https://github.com/{dono}/{repo}/archive/{urllib.parse.quote(ref)}.zip"
        req = urllib.request.Request(zip_url, headers={"User-Agent": "painel-claude-code"})
        with urllib.request.urlopen(req, timeout=120) as r:
            dados = r.read(LIMITE_DOWNLOAD + 1)
        if len(dados) > LIMITE_DOWNLOAD:
            raise ValueError("Repositório grande demais (> 200 MB).")

        self.tmp = Path(tempfile.mkdtemp(prefix="painel-gh-"))
        extrair_zip_seguro(dados, self.tmp)
        raizes = [d for d in self.tmp.iterdir() if d.is_dir()]
        raiz = raizes[0] if len(raizes) == 1 else self.tmp
        self.base = (raiz / sub).resolve() if sub else raiz
        if not self.base.is_dir() or raiz.resolve() not in [self.base, *self.base.parents]:
            self.limpar()
            raise ValueError(f"Caminho '{sub}' não encontrado no repositório.")
        self.skills = achar_skills_em(self.base)
        if not self.skills:
            self.limpar()
            raise ValueError("Não achei nenhum SKILL.md nesse link.")

    def instalar(self, ids, escopo, cwd=None, sobrescrever=False):
        destino = pasta_skills(escopo, cwd)
        mapa = {s["id"]: s for s in self.skills}
        feitas = []
        for sid in ids:
            s = mapa[sid]
            nome = s["nome"] if (s["id"] != "." or s["tem_nome"]) else slug(self.base.name)
            feitas.append(copiar_skill(self.base / sid, destino, nome, sobrescrever))
        return feitas

    def limpar(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


# ============================================================
# 6. GERAR UM SKILL.md USANDO O PRÓPRIO CLAUDE CODE
# ============================================================
# ------------------------------------------------------------
# Atualização das skills a partir do repositório do Painel
# ------------------------------------------------------------
# o repositório tem duas pastas de skills:
#   skills/           → gerais (qualquer pessoa pode usar)
#   skills-projetos/  → de projetos específicos (só são atualizadas se já estiverem instaladas)
REPO_SKILLS = "https://github.com/rafael26042007-max/painel-claude-code/tree/main"
PASTAS_SKILLS = {"skills": "geral", "skills-projetos": "projeto"}


def verificar_skills(escopo, cwd=None, url=REPO_SKILLS):
    """
    Compara as skills do repositório com as instaladas.
    Devolve (varredura, lista). Cada item da lista:
      {"id", "nome", "grupo", "local", "remota", "estado"}
      grupo  = "geral" | "projeto"
      estado = "atualizar" | "nova" | "em_dia"
    Skill de projeto que não está instalada vem com estado "nova", mas não deve ser instalada sozinha.
    Use varredura.instalar([...ids...], escopo, cwd, sobrescrever=True) e depois varredura.limpar().
    """
    v = VarreduraGitHub(url)
    instaladas, _ = listar_skills(escopo, cwd)
    locais = {s["pasta"]: s for s in instaladas}
    lista = []
    for s in v.skills:
        grupo = PASTAS_SKILLS.get(s["id"].split("/")[0])
        if grupo is None:   # SKILL.md fora das duas pastas: ignora
            continue
        loc = locais.get(s["nome"])
        if loc is None:
            estado = "nova"
        elif _numeros_versao(s["versao"]) > _numeros_versao(loc["versao"]):
            estado = "atualizar"
        else:
            estado = "em_dia"
        lista.append({"id": s["id"], "nome": s["nome"], "grupo": grupo, "local": loc["versao"] if loc else "",
                      "remota": s["versao"], "estado": estado})
    return v, lista


def gerar_skill(pedido, cfg):
    exe = achar_claude()
    if not exe:
        raise RuntimeError("Não achei o comando 'claude'.")
    if not pedido.strip():
        raise ValueError("Descreva a skill que você quer.")
    instrucao = (
        "Escreva o conteúdo completo de um arquivo SKILL.md para uma skill do Claude Code.\n"
        "Formato obrigatório: começa com frontmatter YAML entre linhas '---' contendo "
        "'name' (minúsculas, números e hífens) e 'description' (uma frase dizendo QUANDO usar a skill), "
        "depois as instruções em Markdown: objetivo, passo a passo, convenções, exemplos de código "
        "e erros comuns. Seja prático e específico. Escreva em português do Brasil.\n"
        "Responda SOMENTE com o conteúdo do arquivo, sem cercas de código e sem comentários.\n\n"
        f"Pedido do usuário: {pedido}"
    )
    tmp = tempfile.mkdtemp(prefix="painel-gerar-")  # pasta vazia: não lê nenhum projeto seu
    try:
        cmd = [exe, "-p", "--output-format", "json", "--permission-mode", "dontAsk"]
        modelo = (cfg.get("modelo") or "").strip()
        if modelo and MODELO_OK.match(modelo):
            cmd += ["--model", modelo]
        r = subprocess.run(cmd, input=instrucao.encode("utf-8"), cwd=tmp, env=ambiente(cfg), capture_output=True,
                           timeout=600, **_sem_janela())
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    try:
        res = json.loads(r.stdout.decode("utf-8", errors="replace"))
    except json.JSONDecodeError:
        raise RuntimeError((r.stderr or r.stdout).decode("utf-8", errors="replace")[:800] or "Sem resposta.")
    texto = (res.get("result") or "").strip()
    texto = re.sub(r"^```[a-zA-Z]*\n|\n```$", "", texto).strip()
    if res.get("is_error") or not texto:
        raise RuntimeError(texto or "O Claude não devolveu conteúdo.")
    nome = slug(ler_frontmatter(texto).get("name", "nova-skill"))
    return texto + "\n", nome


# ============================================================
# 7. PLUGINS — roda `claude plugin <args>`
# ============================================================
def rodar_plugin(args, cfg):
    exe = achar_claude()
    if not exe:
        raise RuntimeError("Não achei o comando 'claude'.")
    if not args or len(args) > 8:
        raise ValueError("Digite o que vem depois de 'claude plugin'.")
    for a in args:
        if not re.match(r"^[A-Za-z0-9@._:/\-]{1,200}$", a):
            raise ValueError(f"Argumento não permitido: {a!r}")
    r = subprocess.run([exe, "plugin", *args], capture_output=True, timeout=300,
                       stdin=subprocess.DEVNULL, cwd=str(Path.home()), env=ambiente(cfg), **_sem_janela())
    saida = (r.stdout + b"\n" + r.stderr).decode("utf-8", errors="replace").strip()
    return r.returncode, saida
