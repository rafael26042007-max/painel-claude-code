"""
atualizador.py — o app se atualiza sozinho a partir do GitHub.

Como funciona:
  1. Ao abrir, o app lê o arquivo versao.txt do repositório (só a 1ª linha é a versão).
  2. Se for maior que a versão local, baixa o .zip do repositório,
     guarda uma cópia dos arquivos atuais em .backup/ e troca pelos novos.
  3. O app reinicia e mostra as novidades (as outras linhas do versao.txt).

Sua configuração (~/.painel-claude-code.json) e suas skills não são tocadas.
"""

# ============================================================
# 1. CONFIGURAÇÃO
# ============================================================
import io
import shutil
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

REPO = "rafael26042007-max/painel-claude-code"
RAMO = "main"
AQUI = Path(__file__).resolve().parent
ARQ_VERSAO = AQUI / "versao.txt"
# só estes tipos de arquivo são trocados na atualização
EXTENSOES = {".py", ".txt", ".md", ".bat", ".sh", ".ico", ".png"}


# ============================================================
# 2. VERSÕES
# ============================================================
def _numeros(v):
    """'1.2.10' -> (1, 2, 10) para comparar direito."""
    try:
        return tuple(int(x) for x in v.strip().lstrip("v").split("."))
    except ValueError:
        return (0,)


def versao_local():
    try:
        return ARQ_VERSAO.read_text(encoding="utf-8").splitlines()[0].strip()
    except (OSError, IndexError):
        return "0.0.0"


def _baixar(url, limite=50 * 1024 * 1024):
    # o parâmetro ?t= evita pegar uma versão velha do cache do GitHub
    sep = "&" if "?" in url else "?"
    req = urllib.request.Request(f"{url}{sep}t={int(time.time())}",
                                 headers={"User-Agent": "painel-claude-code", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read(limite)


def verificar():
    """Devolve (versão_remota, novidades) se houver atualização; senão None."""
    texto = _baixar(f"https://raw.githubusercontent.com/{REPO}/{RAMO}/versao.txt").decode("utf-8")
    linhas = texto.splitlines()
    if not linhas:
        return None
    remota = linhas[0].strip()
    if _numeros(remota) > _numeros(versao_local()):
        return remota, "\n".join(linhas[1:]).strip()
    return None


# ============================================================
# 3. APLICAR A ATUALIZAÇÃO
# ============================================================
def aplicar():
    """Baixa o repositório e troca os arquivos do app. Devolve a lista de arquivos trocados."""
    dados = _baixar(f"https://github.com/{REPO}/archive/refs/heads/{RAMO}.zip")
    tmp = Path(tempfile.mkdtemp(prefix="painel-update-"))
    try:
        with zipfile.ZipFile(io.BytesIO(dados)) as z:
            for info in z.infolist():
                alvo = (tmp / info.filename).resolve()
                if tmp.resolve() not in alvo.parents:
                    raise ValueError(f"Caminho suspeito na atualização: {info.filename}")
            z.extractall(tmp)
        raiz = next(d for d in tmp.iterdir() if d.is_dir())
        novos = [p for p in raiz.iterdir() if p.is_file() and p.suffix in EXTENSOES]
        if not (raiz / "app.py").is_file() or not (raiz / "versao.txt").is_file():
            raise ValueError("A atualização veio incompleta (sem app.py ou versao.txt).")

        # cópia de segurança da versão atual
        backup = AQUI / ".backup" / versao_local()
        backup.mkdir(parents=True, exist_ok=True)
        for p in AQUI.iterdir():
            if p.is_file() and p.suffix in EXTENSOES:
                shutil.copy2(p, backup / p.name)

        trocados = []
        for p in novos:
            shutil.copy2(p, AQUI / p.name)
            trocados.append(p.name)
        return trocados
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
