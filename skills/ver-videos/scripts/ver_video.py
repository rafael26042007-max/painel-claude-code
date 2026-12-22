"""
ver_video.py — prepara um vídeo (YouTube, Instagram, TikTok, X, Facebook, arquivo local...) para o
Claude "assistir": baixa com yt-dlp, tira quadros com o tempo de cada um, monta folhas de contato
(várias fotos numa imagem só) e pega a fala (legenda do site ou Whisper local).

Uso:
    python ver_video.py URL_OU_ARQUIVO [--pasta saida] [--quadros 24] [--inicio 0:30] [--fim 1:10]
                        [--cookies firefox | --cookies cookies.txt] [--idioma pt] [--sem-fala] [--whisper small]
    python ver_video.py --checar          (só confere se o que precisa está instalado)

Saída (na pasta): RESUMO.md (leia primeiro), folha_01.jpg..., quadros/, fala.txt, info.json, o vídeo.
"""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys

VERSAO = "1.1"
WIN = os.name == "nt"


# ============================================================
# 1. CONFERIR O QUE ESTÁ INSTALADO
# ============================================================
def _tem(cmd):
    return shutil.which(cmd) is not None


def _yt_dlp_cmd():
    """yt-dlp como comando, ou como módulo do Python (pip)."""
    if _tem("yt-dlp"):
        return ["yt-dlp"]
    try:
        import yt_dlp  # noqa: F401
        return [sys.executable, "-m", "yt_dlp"]
    except ImportError:
        return None


def checar(mostrar=True):
    itens = []
    yd = _yt_dlp_cmd()
    versao_yd = ""
    if yd:
        try:
            versao_yd = subprocess.run(yd + ["--version"], capture_output=True, text=True, timeout=60).stdout.strip()
        except Exception:
            pass
    itens.append(("yt-dlp", bool(yd), versao_yd, 'pip install -U "yt-dlp[default,curl-cffi]"'))
    itens.append(("ffmpeg", _tem("ffmpeg") and _tem("ffprobe"), "",
                  "winget install Gyan.FFmpeg" if WIN else "sudo apt install ffmpeg"))
    itens.append(("deno (YouTube)", _tem("deno"), "",
                  "winget install DenoLand.Deno" if WIN else "curl -fsSL https://deno.land/install.sh | sh"))
    try:
        import PIL  # noqa: F401
        tem_pil = True
    except ImportError:
        tem_pil = False
    itens.append(("Pillow (folhas de contato)", tem_pil, "", "pip install pillow"))
    try:
        import faster_whisper  # noqa: F401
        tem_fw = True
    except ImportError:
        tem_fw = False
    itens.append(("faster-whisper (fala sem legenda, opcional)", tem_fw, "", "pip install faster-whisper"))
    if mostrar:
        for nome, ok, ver, como in itens:
            print(f"{'OK ' if ok else 'FALTA'}  {nome} {ver}".rstrip() + ("" if ok else f"   ->  {como}"))
        if not _tem("deno") and _tem("node"):
            print("      (sem deno: dá para usar o Node 22+ com --js-runtimes node; o script já tenta isso)")
    return {nome: ok for nome, ok, _, _ in itens}


# ============================================================
# 2. TEMPO
# ============================================================
def _seg(txt):
    """'1:05' / '65' / '0:01:05.5' -> segundos."""
    if txt is None or txt == "":
        return None
    p = [float(x) for x in str(txt).split(":")]
    s = 0.0
    for x in p:
        s = s * 60 + x
    return s


def _hms(s):
    s = max(0.0, float(s))
    m, x = divmod(s, 60)
    h, m = divmod(int(m), 60)
    return f"{h}:{m:02d}:{x:04.1f}" if h else f"{m}:{x:04.1f}"


def _duracao(caminho):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", caminho],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


# ============================================================
# 3. BAIXAR
# ============================================================
def baixar(url, pasta, cookies=None, idioma="pt"):
    yd = _yt_dlp_cmd()
    if not yd:
        raise SystemExit('Falta o yt-dlp. Instale com: pip install -U "yt-dlp[default,curl-cffi]"')
    cmd = yd + [
        "--no-playlist", "--restrict-filenames",
        "-f", "bv*[height<=720]+ba/b[height<=720]/bv*+ba/b",
        "--merge-output-format", "mp4",
        "--write-info-json", "--write-subs", "--write-auto-subs",
        "--sub-langs", f"{idioma}.*,{idioma},en.*,en", "--sub-format", "vtt/srt/best",
        "--ignore-errors",             # legenda que falha não derruba o vídeo
        "-o", os.path.join(pasta, "video.%(ext)s"),
    ]
    if not _tem("deno") and _tem("node"):
        cmd += ["--js-runtimes", "node"]
    if cookies:
        cmd += ["--cookies", cookies] if os.path.isfile(cookies) else ["--cookies-from-browser", cookies]
    cmd.append(url)
    print("[baixando]", url)
    r = subprocess.run(cmd, capture_output=True, text=True)
    videos = [f for f in glob.glob(os.path.join(pasta, "video.*"))
              if f.rsplit(".", 1)[-1].lower() in ("mp4", "mkv", "webm", "mov", "m4a", "mp3")]
    if not videos:
        erro = (r.stderr or r.stdout).strip().splitlines()
        print("\n".join(erro[-8:]))
        raise SystemExit(_explicar_erro("\n".join(erro)))
    info = {}
    arq_info = os.path.join(pasta, "video.info.json")
    if os.path.isfile(arq_info):
        with open(arq_info, encoding="utf-8") as f:
            info = json.load(f)
        os.replace(arq_info, os.path.join(pasta, "info.json"))
    return sorted(videos, key=os.path.getsize)[-1], info


def _explicar_erro(txt):
    t = txt.lower()
    if "login required" in t or "locked behind the login" in t or "rate-limit" in t:
        return ("Esse site pediu login. Entre na conta no Firefox e rode de novo com --cookies firefox "
                "(no Windows o Chrome não deixa ler os cookies).")
    if "not a bot" in t or "sign in to confirm" in t:
        return "O YouTube pediu confirmação. Rode de novo com --cookies firefox (logado no YouTube pelo Firefox)."
    if "could not copy chrome cookie" in t or "dpapi" in t or "app-bound" in t:
        return "O Chrome bloqueia a leitura dos cookies no Windows. Use --cookies firefox ou um cookies.txt."
    if "javascript runtime" in t or "challenge solving failed" in t:
        return "Falta o Deno para o YouTube: winget install DenoLand.Deno  (depois feche e abra o terminal)."
    if "impersonat" in t:
        return 'Esse site precisa do curl-cffi: pip install -U "yt-dlp[default,curl-cffi]"'
    if "unsupported url" in t:
        return "O yt-dlp não conhece esse site/link. Confira o link ou baixe o vídeo e passe o arquivo."
    if "unable to connect" in t or "getaddrinfo" in t or "timed out" in t or "connection" in t and "refused" in t:
        return "Sem conexão com o site (internet, proxy ou firewall). Confira a internet e tente de novo."
    if "private" in t or "unavailable" in t:
        return "O vídeo é privado, foi apagado ou não está disponível na sua região."
    return "O download falhou. Atualize o yt-dlp (pip install -U \"yt-dlp[default,curl-cffi]\") e tente de novo."


# ============================================================
# 4. QUADROS E FOLHAS DE CONTATO
# ============================================================
def tirar_quadros(video, pasta, n=None, inicio=None, fim=None, lado=640):
    dur = _duracao(video)
    a = inicio or 0.0
    b = min(fim, dur) if fim else dur
    trecho = max(0.1, b - a)
    if not n:
        n = int(max(6, min(36, round(trecho / 2))))       # ~1 quadro a cada 2 s, entre 6 e 36
    os.makedirs(os.path.join(pasta, "quadros"), exist_ok=True)
    quadros = []
    for i in range(n):
        t = a + trecho * (i + 0.5) / n
        saida = os.path.join(pasta, "quadros", f"q{i + 1:02d}_{t:07.1f}s.jpg")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", video, "-frames:v", "1",
                        "-vf", f"scale='if(gt(iw,ih),{lado},-2)':'if(gt(iw,ih),-2,{lado})'", "-q:v", "4", saida])
        if os.path.isfile(saida):
            quadros.append((t, saida))
    return quadros, dur


def marcar_repetidos(quadros, limite=2.0, mudou=0.001):
    """Quadro quase igual ao último diferente vira repetido (vídeo parado, tutorial, pessoa falando):
    assim o Claude não gasta leitura com fotos iguais. Devolve [(t, caminho, igual_a)], igual_a = nº do
    quadro de que ele é cópia, ou None. Repetido = diferença média de brilho < limite (0–255) E menos de
    0,1% dos pontos mudaram mais de 40 de brilho. Compara no tamanho do quadro (não em miniatura), para
    legenda ou texto novo na tela não sumir, mesmo ocupando pouco espaço."""
    try:
        from PIL import Image, ImageChops, ImageStat
    except ImportError:
        return [(t, p, None) for t, p in quadros]
    saida, ref, ref_n = [], None, None
    for i, (t, p) in enumerate(quadros):
        mini = Image.open(p).convert("L")
        if ref is not None and ref.size == mini.size:
            dif = ImageChops.difference(mini, ref)
            fortes = sum(dif.histogram()[41:]) / (mini.width * mini.height)   # pontos que mudaram > 40
            if ImageStat.Stat(dif).mean[0] < limite and fortes < mudou:
                saida.append((t, p, ref_n))
                continue
        ref, ref_n = mini, i + 1
        saida.append((t, p, None))
    return saida


def folhas_de_contato(quadros, pasta, por_folha=9, colunas=3):
    """quadros = [(t, caminho, igual_a)] de marcar_repetidos: só entram os diferentes, com o número original."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        print("[aviso] sem Pillow: sem folhas de contato, leia os quadros soltos da pasta quadros/")
        return []
    folhas = []
    unicos = [(n + 1, t, p) for n, (t, p, igual) in enumerate(quadros) if igual is None]
    for k in range(0, len(unicos), por_folha):
        grupo = unicos[k:k + por_folha]
        imgs = [Image.open(p).convert("RGB") for _, _, p in grupo]
        w = max(i.width for i in imgs)
        h = max(i.height for i in imgs)
        lin = (len(imgs) + colunas - 1) // colunas
        cols = min(colunas, len(imgs))
        folha = Image.new("RGB", (cols * w, lin * h), (20, 20, 20))
        d = ImageDraw.Draw(folha)
        try:
            fonte = ImageFont.truetype("arial.ttf" if WIN else "DejaVuSans-Bold.ttf", max(16, h // 14))
        except OSError:
            fonte = ImageFont.load_default()
        for j, ((num, t, _), im) in enumerate(zip(grupo, imgs)):
            x, y = (j % cols) * w, (j // cols) * h
            folha.paste(im, (x, y))
            rotulo = f"#{num}  {_hms(t)}"
            caixa = d.textbbox((0, 0), rotulo, font=fonte)
            d.rectangle([x, y, x + caixa[2] + 12, y + caixa[3] + 10], fill=(0, 0, 0))
            d.text((x + 6, y + 4), rotulo, fill=(255, 220, 0), font=fonte)
        nome = os.path.join(pasta, f"folha_{len(folhas) + 1:02d}.jpg")
        folha.save(nome, quality=85)
        folhas.append(nome)
    return folhas


# ============================================================
# 5. FALA (legenda do site ou Whisper)
# ============================================================
def _ler_legenda(arquivo):
    """VTT/SRT -> lista [(seg, texto)] sem repetição (legenda automática do YouTube repete linhas)."""
    linhas, t, vistos = [], None, set()
    tempo = re.compile(r"(\d+:)?\d+:\d+[.,]\d+\s*-->")
    with open(arquivo, encoding="utf-8", errors="replace") as f:
        for ln in f:
            ln = ln.strip()
            if tempo.match(ln):
                t = _seg(ln.split("-->")[0].strip().replace(",", "."))
                continue
            if not ln or ln.isdigit() or ln.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")):
                continue
            txt = re.sub(r"<[^>]+>", "", ln).strip()
            if txt and txt not in vistos:
                vistos.add(txt)
                linhas.append((t or 0.0, txt))
    return linhas


def pegar_fala(video, pasta, idioma="pt", modelo_whisper="small", usar_whisper=True):
    legendas = sorted(glob.glob(os.path.join(pasta, "video*.vtt")) + glob.glob(os.path.join(pasta, "video*.srt")))
    if legendas:
        # prefere o idioma pedido, e a legenda manual à automática
        legendas.sort(key=lambda p: (f".{idioma}" not in os.path.basename(p), "orig" in p, len(p)))
        linhas = _ler_legenda(legendas[0])
        if linhas:
            return linhas, f"legenda ({os.path.basename(legendas[0])})"
    if not usar_whisper:
        return [], "sem legenda (fala não transcrita: --sem-fala)"
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return [], "sem legenda e sem faster-whisper (pip install faster-whisper para transcrever a fala)"
    print(f"[fala] transcrevendo com Whisper '{modelo_whisper}' (pode levar uns minutos)...")
    modelo = None
    for dev, tipo in (("cuda", "float16"), ("cpu", "int8")):
        try:
            modelo = WhisperModel(modelo_whisper, device=dev, compute_type=tipo)
            segs, inf = modelo.transcribe(video, vad_filter=True)
            linhas = [(s.start, s.text.strip()) for s in segs if s.text.strip()]
            return linhas, f"Whisper {modelo_whisper} no {dev} (idioma detectado: {inf.language})"
        except Exception as e:  # sem CUDA, sem cuDNN etc. -> tenta CPU
            print(f"[fala] {dev} não deu ({type(e).__name__}); tentando outra opção")
    return [], "Whisper falhou (veja as mensagens acima)"


# ============================================================
# 6. JUNTAR TUDO
# ============================================================
def ver(alvo, pasta=None, quadros=None, inicio=None, fim=None, cookies=None, idioma="pt",
        usar_whisper=True, modelo_whisper="small"):
    for prog in ("ffmpeg", "ffprobe"):
        if not _tem(prog):
            raise SystemExit("Falta o ffmpeg: " + ("winget install Gyan.FFmpeg" if WIN else "sudo apt install ffmpeg"))
    local = os.path.isfile(alvo)
    if not pasta:
        base = os.path.splitext(os.path.basename(alvo))[0] if local else re.sub(r"\W+", "_", alvo.split("//")[-1])[:60]
        pasta = os.path.join(os.getcwd(), "videos_vistos", base.strip("_") or "video")
    os.makedirs(pasta, exist_ok=True)
    if local:
        video, info = os.path.abspath(alvo), {}
        for ext in (".vtt", ".srt"):     # legenda ao lado do arquivo, se houver
            lado = os.path.splitext(alvo)[0] + ext
            if os.path.isfile(lado):
                shutil.copy(lado, os.path.join(pasta, "video" + ext))
    else:
        video, info = baixar(alvo, pasta, cookies, idioma)
    qs, dur = tirar_quadros(video, pasta, quadros, _seg(inicio), _seg(fim))
    qs = marcar_repetidos(qs)
    diferentes = sum(1 for q in qs if q[2] is None)
    folhas = folhas_de_contato(qs, pasta)
    a, b = (_seg(inicio) or 0.0), (_seg(fim) or dur)
    fala, origem = pegar_fala(video, pasta, idioma, modelo_whisper, usar_whisper)
    fala_trecho = [(t, x) for t, x in fala if a - 1 <= t <= b + 1]
    if fala:
        with open(os.path.join(pasta, "fala.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(f"[{_hms(t)}] {x}" for t, x in fala))

    def campo(k):
        v = info.get(k)
        return str(v) if v not in (None, "") else "—"
    desc = (info.get("description") or "").strip()
    md = [f"# {campo('title') if info else os.path.basename(video)}", "",
          f"- Fonte: {alvo}",
          f"- Autor: {campo('uploader')}  ·  Publicado: {campo('upload_date')}",
          f"- Duração: {_hms(dur)}  ·  Trecho analisado: {_hms(a)} → {_hms(b)}",
          f"- Visualizações: {campo('view_count')}  ·  Curtidas: {campo('like_count')}  ·  Comentários: {campo('comment_count')}",
          f"- Arquivo: {video}", "",
          "## Descrição", "", (desc[:1500] + (" …" if len(desc) > 1500 else "")) if desc else "—", "",
          "## Imagens (leia estas, nesta ordem)", ""]
    md += [f"- {f}" for f in folhas] or [f"- {p}" for _, p, igual in qs if igual is None]
    md += ["", f"Quadros: {len(qs)} tirados, {diferentes} diferentes (os repetidos não entram nas folhas). "
           "O número aparece no canto de cada foto:", ""]
    md += [f"- #{i + 1}  {_hms(t)}" + (f"  — igual ao #{igual}" if igual else "") for i, (t, _, igual) in enumerate(qs)]
    md += ["", f"## Fala — {origem}", ""]
    md += [f"[{_hms(t)}] {x}" for t, x in fala_trecho[:400]] or ["(nenhuma fala transcrita)"]
    if len(fala_trecho) > 400:
        md.append(f"… (+{len(fala_trecho) - 400} linhas em fala.txt)")
    md += ["", "## Limites", "",
           "- São quadros soltos: movimento rápido entre dois quadros não aparece. Para ver um trecho com mais "
           "detalhe, rode de novo com --inicio/--fim e mais --quadros.",
           "- Música e sons sem fala não são descritos; só a fala vira texto."]
    resumo = os.path.join(pasta, "RESUMO.md")
    with open(resumo, "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")
    print(f"[pronto] {resumo}\n         {len(qs)} quadros ({diferentes} diferentes) em {len(folhas)} folha(s) · fala: {origem}")
    return resumo


def main():
    ap = argparse.ArgumentParser(description="Prepara um vídeo para o Claude assistir (quadros + fala).")
    ap.add_argument("alvo", nargs="?", help="link do vídeo ou caminho de um arquivo")
    ap.add_argument("--pasta")
    ap.add_argument("--quadros", type=int, help="quantos quadros (padrão: ~1 a cada 2 s, entre 6 e 36)")
    ap.add_argument("--inicio", help="ex.: 0:30")
    ap.add_argument("--fim", help="ex.: 1:10")
    ap.add_argument("--cookies", help="firefox (ou outro navegador) ou caminho de um cookies.txt")
    ap.add_argument("--idioma", default="pt")
    ap.add_argument("--sem-fala", action="store_true", help="não roda o Whisper")
    ap.add_argument("--whisper", default="small", help="modelo do Whisper: tiny, base, small, medium...")
    ap.add_argument("--checar", action="store_true")
    x = ap.parse_args()
    if x.checar or not x.alvo:
        print(f"ver_video {VERSAO}")
        checar()
        return
    ver(x.alvo, x.pasta, x.quadros, x.inicio, x.fim, x.cookies, x.idioma, not x.sem_fala, x.whisper)


if __name__ == "__main__":
    main()
