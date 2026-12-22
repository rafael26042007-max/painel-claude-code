---
name: ver-videos
description: Faz o Claude assistir vídeos — baixa (yt-dlp), tira quadros com o tempo de cada um e pega a fala (legenda ou Whisper). Use sempre que aparecer um link de vídeo (YouTube, Shorts, Instagram/Reels, TikTok, X/Twitter, Facebook, Kwai, Vimeo, Twitch) ou um arquivo de vídeo (.mp4, .mov, .webm, .mkv) e a pessoa quiser saber o que tem nele — "vê esse vídeo", "resume", "o que ele fala", "o que aparece em 1:20", "transcreve", "analisa esse reel", "copia a ideia desse vídeo" —, mesmo que ela só cole o link sem explicar. Não use para criar ou editar vídeo.
metadata:
  version: "1.1"
---

# Ver vídeos (YouTube, Instagram, TikTok e outros)

O Claude não assiste vídeo direto. Esta skill transforma o vídeo em coisas que ele consegue ler:
**folhas de contato** (vários quadros numa imagem, cada um com número e tempo) e **texto da fala**
(legenda do site ou transcrição local com Whisper). Tudo roda no computador do usuário.

Script: `scripts/ver_video.py` (pasta desta skill). Usa yt-dlp, ffmpeg e Pillow; Deno para o YouTube;
faster-whisper é opcional.

## Passo a passo

1. **Conferir as dependências** (só na primeira vez ou se der erro):
   ```
   python "<pasta da skill>/scripts/ver_video.py" --checar
   ```
   Se faltar algo, mostre ao usuário o comando de instalação que o script imprimiu e peça para ele
   instalar (ou instale, se ele deixar). No Windows:
   - `pip install -U "yt-dlp[default,curl-cffi]"` — yt-dlp com o resolvedor do YouTube e o curl-cffi (Instagram/TikTok)
   - `winget install Gyan.FFmpeg` — ffmpeg
   - `winget install DenoLand.Deno` — obrigatório para o YouTube (sem ele, o YouTube falha ou vem sem formatos)
   - `pip install pillow` — folhas de contato
   - `pip install faster-whisper` — opcional, só para vídeo sem legenda
   Depois do winget, o terminal precisa ser fechado e aberto de novo para achar o programa.

2. **Preparar o vídeo:**
   ```
   python "<pasta da skill>/scripts/ver_video.py" "LINK_OU_ARQUIVO"
   ```
   Opções:
   - `--inicio 0:30 --fim 1:10` — só um trecho (use para vídeo longo ou para olhar um momento com detalhe)
   - `--quadros 24` — quantidade de quadros (padrão: ~1 a cada 2 s, entre 6 e 36)
   - `--cookies firefox` — para conteúdo que pede login (Instagram quase sempre pede). Use o Firefox:
     no Windows o Chrome bloqueia a leitura dos cookies. Também aceita um `cookies.txt`.
   - `--idioma pt` — idioma preferido da legenda · `--sem-fala` — não roda o Whisper
   - `--whisper small` — modelo do Whisper (tiny/base rápidos, small bom, medium melhor e mais lento)
   - `--pasta caminho` — onde salvar (padrão: `videos_vistos/<nome>` na pasta de trabalho)

3. **Ler o resultado, nesta ordem:**
   1. `RESUMO.md` — título, autor, duração, descrição, lista das imagens, tempo de cada quadro e a fala.
   2. Cada `folha_XX.jpg` listada (com a ferramenta de ler arquivos/imagens), na ordem.
   Não leia os quadros soltos da pasta `quadros/` se as folhas existirem: as folhas já têm tudo.
   Quadros quase iguais ao anterior (vídeo parado, pessoa falando, tela de texto) não entram nas folhas:
   no RESUMO eles aparecem como "igual ao #N". Isso economiza leitura; trate o trecho como "sem mudança
   visível" entre aqueles tempos.

4. **Responder** ao que o usuário pediu, citando os tempos (ex.: "em 0:12 aparece…").

## Regras

- **Só diga o que viu nos quadros ou leu na fala.** Entre dois quadros pode acontecer coisa que você
  não viu: diga isso quando importar e, se precisar, rode de novo com `--inicio/--fim` e mais quadros.
- Música, efeitos e sons sem fala **não** viram texto. Não invente a música nem o tom de voz.
- Vídeo longo (mais de ~10 min): comece pelo vídeo todo com poucos quadros e pela fala; depois olhe
  os trechos que importam. Cada folha de contato gasta contexto: não leia dezenas sem necessidade.
- Se o erro for de conexão e você estiver num ambiente na nuvem (o chat do claude.ai, por exemplo),
  o site provavelmente está bloqueado ali: diga isso e peça para rodar no Claude Code do computador da
  pessoa ou para ela mandar o arquivo do vídeo. Não descreva o vídeo pelo título ou pelo link.
- Se o download falhar, o script imprime o motivo em português (login, Deno, cookies do Chrome, sem
  conexão, vídeo privado). Siga a dica. Não tente contornar bloqueio de site, paywall ou DRM.
- O vídeo baixado é para o usuário analisar. Não publique de novo nem distribua o vídeo de outra pessoa.
  Só use `--cookies` com a conta do próprio usuário e com o consentimento dele.
- Se o usuário quiser, apague a pasta `videos_vistos/<nome>` no fim (ela guarda o vídeo inteiro).

## Problemas comuns

| Mensagem | O que fazer |
|---|---|
| `No supported JavaScript runtime` / `challenge solving failed` | Instalar o Deno (`winget install DenoLand.Deno`) e reabrir o terminal; atualizar o yt-dlp |
| `Sign in to confirm you're not a bot` | `--cookies firefox` (logado no YouTube pelo Firefox) |
| Instagram: `login required` / `rate-limit` | `--cookies firefox` (logado no Instagram pelo Firefox) |
| `Could not copy Chrome cookie database` / `DPAPI` | Usar Firefox ou exportar um `cookies.txt` |
| `impersonation` | `pip install -U "yt-dlp[default,curl-cffi]"` |
| Funcionava e parou | Os sites mudam: `pip install -U "yt-dlp[default,curl-cffi]"` |
