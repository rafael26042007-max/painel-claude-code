"""
app.py — Painel Claude Code (app de desktop, sem navegador).

Abre uma janela para:
  • conversar com o Claude Code instalado no seu PC (inclusive via Ollama)
  • ver, criar, editar e apagar skills
  • instalar skills do GitHub, de arquivos .zip/.skill ou de modelos prontos
  • gerar skills novas pedindo ao próprio Claude Code
  • rodar comandos `claude plugin ...`

Rodar:  py app.py   (Windows)   |   python3 app.py   (Linux)
Precisa: pip install PySide6
"""

# ============================================================
# 1. IMPORTS
# ============================================================
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QByteArray, QEvent, QObject, Qt, QThread, QTimer, Signal, QUrl
from PySide6.QtGui import QDesktopServices, QFont, QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame,
    QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QRadioButton, QScrollArea, QSizePolicy,
    QStackedWidget,
    QTextBrowser, QVBoxLayout, QWidget,
)

import atualizador
import icone
import nucleo
from modelos import MODELOS

# ============================================================
# 2. ESTILO (tema escuro, laranja do Claude)
# ============================================================
LARANJA = "#d97757"
ESTILO = f"""
* {{ font-family: 'Segoe UI', 'Ubuntu', 'Noto Sans', sans-serif; font-size: __PT__pt; color: #e8e6e3; }}
QMainWindow, QDialog, QWidget#fundo {{ background: #141413; }}
QFrame#barra {{ background: #1c1b1a; border-right: 1px solid #2c2b29; }}
QListWidget#menu {{ background: transparent; border: none; outline: none; }}
QListWidget#menu::item {{ padding: 10px 14px; border-radius: 8px; margin: 2px 8px; }}
QListWidget#menu::item:selected {{ background: #2e2c2a; color: {LARANJA}; }}
QListWidget#menu::item:hover {{ background: #262523; }}
QListWidget#menuc {{ background: transparent; border: none; outline: none; }}
QListWidget#menuc::item {{ padding: 10px 0px; border-radius: 8px; margin: 2px 6px; }}
QListWidget#menuc::item:selected {{ background: #2e2c2a; }}
QListWidget#menuc::item:hover {{ background: #262523; }}
QLabel#titulo {{ font-size: __PT_TITULO__pt; font-weight: 600; }}
QLabel#sub {{ color: #9b978f; }}
QLineEdit, QPlainTextEdit, QComboBox, QTextBrowser, QListWidget {{
    background: #1f1e1d; border: 1px solid #34322f; border-radius: 8px; padding: 6px;
    selection-background-color: {LARANJA};
}}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{ border-color: {LARANJA}; }}
QComboBox QAbstractItemView {{ background: #1f1e1d; border: 1px solid #34322f; }}
QPushButton {{ background: #2a2927; border: 1px solid #3a3835; border-radius: 8px; padding: 7px 14px; }}
QPushButton:hover {{ background: #33312e; }}
QPushButton:disabled {{ color: #6b6862; }}
QPushButton#primario {{ background: {LARANJA}; border-color: {LARANJA}; color: #141413; font-weight: 600; }}
QPushButton#primario:hover {{ background: #e5896b; }}
QPushButton#perigo {{ color: #f08c7a; }}
QGroupBox {{ border: 1px solid #2f2d2a; border-radius: 10px; margin-top: 14px; padding: 12px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 4px; color: {LARANJA}; font-weight: 600; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: #3a3835; border-radius: 5px; min-height: 30px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: #3a3835; border-radius: 5px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QStatusBar {{ background: #1c1b1a; color: #9b978f; }}
"""
ESTILO_BASE = ESTILO


def estilo(pt=10):
    """O mesmo tema escuro, com o tamanho de letra escolhido (zoom)."""
    return ESTILO_BASE.replace("__PT__", str(pt)).replace("__PT_TITULO__", str(pt + 5))


ESTILO = estilo(10)
ZOOM_MIN, ZOOM_MAX = 7, 18

MONO = QFont("Cascadia Mono, Consolas, DejaVu Sans Mono, monospace")
MONO.setStyleHint(QFont.Monospace)


# ============================================================
# 3. TAREFAS EM SEGUNDO PLANO (para a janela não travar)
# ============================================================
class Tarefa(QThread):
    """Roda uma função demorada fora da tela e avisa quando termina."""
    ok = Signal(object)
    erro = Signal(str)

    def __init__(self, funcao, *args):
        super().__init__()
        self.funcao, self.args = funcao, args

    def run(self):
        try:
            self.ok.emit(self.funcao(*self.args))
        except Exception as e:  # noqa: BLE001
            self.erro.emit(str(e))


class TrabalhoChat(QThread):
    """Lê os eventos do `claude -p` e manda cada um para a tela."""
    evento = Signal(dict)
    erro = Signal(str)

    def __init__(self, prompt, cfg, sessao):
        super().__init__()
        self.prompt, self.cfg, self.sessao = prompt, dict(cfg), sessao
        self.execucao = None

    def run(self):
        try:
            self.execucao = nucleo.ExecucaoClaude(self.prompt, self.cfg, self.sessao)
            for ev in self.execucao.eventos():
                self.evento.emit(ev)
        except Exception as e:  # noqa: BLE001
            self.erro.emit(str(e))

    def parar(self):
        if self.execucao:
            self.execucao.parar()


def caixa_encolhivel(combo, letras=10):
    """A caixa não usa o maior item como largura mínima (senão a janela não encolhe)."""
    combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    combo.setMinimumContentsLength(letras)


def rodar(pai, funcao, *args, ok=None, erro=None):
    """Atalho: roda 'funcao' em segundo plano e guarda a referência no 'pai'."""
    t = Tarefa(funcao, *args)
    if ok:
        t.ok.connect(ok)
    t.erro.connect(erro or (lambda msg: QMessageBox.warning(pai, "Erro", msg)))
    pai._tarefas = [x for x in getattr(pai, "_tarefas", []) if x.isRunning()] + [t]
    t.start()
    return t


def abrir_pasta(caminho):
    Path(caminho).mkdir(parents=True, exist_ok=True)
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(caminho)))


# ============================================================
# 4. EDITOR DE SKILL (janela que abre por cima)
# ============================================================
class EditorSkill(QDialog):
    def __init__(self, pai, cfg, nome="", conteudo="", editando=False):
        super().__init__(pai)
        self.cfg, self.editando = cfg, editando
        self.setWindowTitle("Editar skill" if editando else "Nova skill")
        self.resize(820, 640)
        lay = QVBoxLayout(self)

        linha = QHBoxLayout()
        linha.addWidget(QLabel("Nome da pasta:"))
        self.nome = QLineEdit(nome)
        self.nome.setPlaceholderText("ex.: blender-bpy (minúsculas, números e hífen)")
        self.nome.setReadOnly(editando)
        linha.addWidget(self.nome, 1)
        linha.addWidget(QLabel("Instalar em:"))
        self.escopo = QComboBox()
        self.escopo.addItems(["Pessoal (todas as pastas)", "Só no projeto atual"])
        self.escopo.setEnabled(not editando)
        linha.addWidget(self.escopo)
        lay.addLayout(linha)

        self.texto = QPlainTextEdit(conteudo)
        self.texto.setFont(MONO)
        lay.addWidget(self.texto, 1)

        dica = QLabel("O 'description' no topo diz ao Claude QUANDO usar a skill. Capriche nele.")
        dica.setObjectName("sub")
        lay.addWidget(dica)

        botoes = QHBoxLayout()
        botoes.addStretch()
        cancelar = QPushButton("Cancelar")
        cancelar.clicked.connect(self.reject)
        salvar = QPushButton("Salvar skill")
        salvar.setObjectName("primario")
        salvar.clicked.connect(self.salvar)
        botoes.addWidget(cancelar)
        botoes.addWidget(salvar)
        lay.addLayout(botoes)

    def definir_escopo(self, escopo):
        self.escopo.setCurrentIndex(1 if escopo == "projeto" else 0)

    def escopo_escolhido(self):
        return "projeto" if self.escopo.currentIndex() == 1 else "pessoal"

    def salvar(self):
        try:
            nome = self.nome.text().strip()
            sobrescrever = self.editando
            destino = nucleo.caminho_skill(self.escopo_escolhido(), self.cfg["cwd"], nome)
            if destino.exists() and not sobrescrever:
                r = QMessageBox.question(self, "Já existe", f"A skill '{nome}' já existe. Substituir?")
                if r != QMessageBox.Yes:
                    return
                sobrescrever = True
            nucleo.salvar_skill(self.escopo_escolhido(), self.cfg["cwd"], nome,
                                self.texto.toPlainText(), sobrescrever)
            self.accept()
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Não deu para salvar", str(e))


# ============================================================
# 5. PÁGINA: CHAT COM O CLAUDE CODE
# ============================================================
class PaginaChat(QWidget):
    def __init__(self, janela):
        super().__init__()
        self.janela = janela
        self.sessao = None
        self.trabalho = None
        self.blocos = []           # lista de (tipo, texto) mostrada na conversa
        self.atual = None          # índice do bloco do Claude que está recebendo texto
        self.recebeu_delta = False
        self.sujo = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)

        # --- barra de configuração ---
        topo = QGridLayout()
        cfg = janela.cfg
        topo.addWidget(QLabel("Pasta de trabalho"), 0, 0)
        self.pasta = QLineEdit(cfg["cwd"])
        self.pasta.editingFinished.connect(self.guardar)
        topo.addWidget(self.pasta, 0, 1, 1, 3)
        escolher = QPushButton("Escolher…")
        escolher.clicked.connect(self.escolher_pasta)
        topo.addWidget(escolher, 0, 4)

        topo.addWidget(QLabel("Conexão"), 1, 0)
        self.provedor = QComboBox()
        self.provedor.setFocusPolicy(Qt.StrongFocus)
        self.provedor.addItem("Ollama (local)", "ollama")
        self.provedor.addItem("Conta Anthropic", "anthropic")
        self.provedor.setCurrentIndex(0 if cfg["provedor"] == "ollama" else 1)
        self.provedor.currentIndexChanged.connect(self.guardar)
        topo.addWidget(self.provedor, 1, 1)

        self.modelo = QComboBox()
        self.modelo.setEditable(True)
        self.modelo.setEditText(cfg["modelo"])
        self.modelo.lineEdit().setPlaceholderText("modelo (vazio = padrão)")
        self.modelo.currentTextChanged.connect(lambda _: self.guardar())
        self.modelo.activated.connect(self.ao_escolher_modelo)
        self.modelo.setMinimumWidth(120)
        topo.addWidget(self.modelo, 1, 2)

        self.modo = QComboBox()
        rotulos = {"default": "Pedir permissão (nega no -p)", "acceptEdits": "Aceitar edições",
                   "auto": "Automático", "plan": "Só planejar", "dontAsk": "Nunca perguntar (nega)",
                   "bypassPermissions": "Liberar tudo (cuidado!)"}
        for m in nucleo.MODOS:
            self.modo.addItem(rotulos[m], m)
        self.modo.setCurrentIndex(nucleo.MODOS.index(cfg.get("modo", "auto")))
        self.modo.currentIndexChanged.connect(self.guardar)
        topo.addWidget(self.modo, 1, 3)

        nova = QPushButton("Nova conversa")
        nova.clicked.connect(self.nova_conversa)
        topo.addWidget(nova, 1, 4)
        for combo in (self.provedor, self.modelo, self.modo):
            caixa_encolhivel(combo)

        # --- força (effort) ---
        topo.addWidget(QLabel("Força"), 2, 0)
        self.esforco = QComboBox()
        nomes_forca = {"auto": "Automática (o app escolhe)", "low": "Baixa", "medium": "Média",
                       "high": "Alta", "xhigh": "Muito alta", "max": "Máxima"}
        for e in nucleo.ESFORCOS:
            self.esforco.addItem(nomes_forca[e], e)
        self.esforco.setCurrentIndex(nucleo.ESFORCOS.index(cfg.get("esforco", "auto")))
        self.esforco.currentIndexChanged.connect(self.guardar)
        caixa_encolhivel(self.esforco)
        topo.addWidget(self.esforco, 2, 1)
        dica_forca = QLabel("Automática: “opa” vai em baixa, pedidos de código em alta.")
        dica_forca.setObjectName("sub")
        dica_forca.setWordWrap(True)
        dica_forca.setMinimumWidth(10)
        self.dica_forca = dica_forca
        topo.addWidget(dica_forca, 2, 2, 1, 2)
        self.manter = QCheckBox("Manter modelo carregado")
        self.manter.setToolTip("Ollama: aquece o modelo ao abrir, mantém na memória enquanto o app\n"
                               "estiver aberto e libera a placa de vídeo ao fechar.")
        self.manter.setChecked(cfg.get("manter_carregado", True))
        self.manter.toggled.connect(self.guardar)
        topo.addWidget(self.manter, 2, 4)

        # --- ferramentas (MCPs) liberadas: o Painel não tem como pedir permissão ---
        topo.addWidget(QLabel("Ferramentas"), 3, 0)
        self.caixa_ferramentas = QHBoxLayout()
        self.caixa_ferramentas.setContentsMargins(0, 0, 0, 0)
        linha_ferr = QWidget()
        linha_ferr.setLayout(self.caixa_ferramentas)
        topo.addWidget(linha_ferr, 3, 1, 1, 3)
        recarregar = QPushButton("↻ Recarregar")
        recarregar.setToolTip("Lê de novo os MCPs instalados (claude mcp add …)")
        recarregar.clicked.connect(self.montar_ferramentas)
        topo.addWidget(recarregar, 3, 4)
        self.checks_ferramentas = {}
        self.montar_ferramentas()
        topo.setColumnStretch(1, 1)
        topo.setColumnStretch(3, 1)
        # a grade de ajustes fica dentro de um painel que pode recolher
        self.area_ajustes = QWidget()
        self.area_ajustes.setLayout(topo)
        topo.setContentsMargins(0, 0, 0, 0)

        # linha de resumo (aparece com os ajustes recolhidos)
        resumo = QHBoxLayout()
        self.botao_ajustes = QPushButton("⚙ Ajustes ▾")
        self.botao_ajustes.clicked.connect(lambda: self.mostrar_ajustes(not self.area_ajustes.isVisible()))
        self.botao_ajustes.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)   # não estica
        resumo.addWidget(self.botao_ajustes)
        self.resumo = QLabel("")
        self.resumo.setObjectName("sub")
        self.resumo.setMinimumWidth(10)
        resumo.addWidget(self.resumo, 1)
        self.nova_mini = QPushButton("Nova")
        self.nova_mini.setToolTip("Nova conversa")
        self.nova_mini.clicked.connect(self.nova_conversa)
        resumo.addWidget(self.nova_mini)
        resumo.addStretch(0)
        self.linha_resumo = QWidget()
        self.linha_resumo.setLayout(resumo)
        resumo.setContentsMargins(0, 0, 0, 0)

        lay.addWidget(self.linha_resumo)
        lay.addWidget(self.area_ajustes)
        self.mostrar_ajustes(True)

        # --- conversa ---
        self.conversa = QTextBrowser()
        self.conversa.setOpenLinks(False)                 # a gente decide como abrir cada link
        self.conversa.anchorClicked.connect(QDesktopServices.openUrl)  # foto → visualizador do Windows
        lay.addWidget(self.conversa, 1)

        # --- entrada ---
        self.entrada = QPlainTextEdit()
        self.entrada.setPlaceholderText("Mensagem para o Claude Code…  (Ctrl+Enter envia)")
        self.entrada.setFixedHeight(90)
        lay.addWidget(self.entrada)
        QShortcut(QKeySequence("Ctrl+Return"), self.entrada, activated=self.enviar)

        baixo = QHBoxLayout()
        self.status = QLabel("Pronto.")
        self.status.setObjectName("sub")
        baixo.addWidget(self.status, 1)
        self.botao_parar = QPushButton("Parar")
        self.botao_parar.setObjectName("perigo")
        self.botao_parar.setEnabled(False)
        self.botao_parar.clicked.connect(self.parar)
        self.botao_enviar = QPushButton("Enviar")
        self.botao_enviar.setObjectName("primario")
        self.botao_enviar.clicked.connect(self.enviar)
        baixo.addWidget(self.botao_parar)
        baixo.addWidget(self.botao_enviar)
        lay.addLayout(baixo)

        # redesenha a conversa no máximo a cada 80 ms (streaming fica leve)
        self.relogio = QTimer(self)
        self.relogio.timeout.connect(self.redesenhar)
        self.relogio.start(80)

        # cronômetro: mostra há quantos segundos o Claude está pensando
        self.cronometro = QTimer(self)
        self.cronometro.timeout.connect(self.tique)
        self.t0 = None

        self.atualizar_modelos()
        self.adicionar("info", "Dica: digite `/nome-da-skill` no começo da mensagem para chamar uma skill direto.")

    # ---------- configuração ----------
    def montar_ferramentas(self):
        """Uma caixinha para cada MCP instalado. Marcado = liberado nas mensagens do Painel."""
        while self.caixa_ferramentas.count():
            w = self.caixa_ferramentas.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.checks_ferramentas = {}
        liberadas = set(self.janela.cfg.get("ferramentas_liberadas") or [])
        nomes = nucleo.ler_mcps(self.janela.cfg.get("cwd"))
        if not nomes:
            aviso = QLabel("Nenhum MCP instalado (ex.: claude mcp add --scope user blender uvx mcp-for-blender)")
            aviso.setObjectName("sub")
            aviso.setWordWrap(True)
            aviso.setMinimumWidth(10)
            self.caixa_ferramentas.addWidget(aviso, 1)
            return
        for nome in nomes:
            c = QCheckBox(nome)
            c.setChecked(nome in liberadas)
            c.setToolTip(f"Libera as ferramentas mcp__{nome}__* sem pedir permissão\n"
                         "e avisa o modelo que ele pode usá-las.")
            c.toggled.connect(self.guardar)
            self.caixa_ferramentas.addWidget(c)
            self.checks_ferramentas[nome] = c
        self.caixa_ferramentas.addStretch()

    def mostrar_ajustes(self, mostrar):
        """Abre/fecha a área de ajustes. Fechada, sobra só uma linha com o resumo."""
        self.area_ajustes.setVisible(mostrar)
        self.botao_ajustes.setText("⚙ Ajustes ▴" if mostrar else "⚙ Ajustes ▾")
        self.resumo.setVisible(not mostrar)
        self.nova_mini.setVisible(not mostrar)
        self.atualizar_resumo()

    def atualizar_resumo(self):
        if not hasattr(self, "resumo"):
            return
        cfg = self.janela.cfg
        conexao = "Ollama" if cfg.get("provedor") == "ollama" else "Anthropic"
        modelo = cfg.get("modelo") or "padrão"
        forca = {"auto": "força auto"}.get(cfg.get("esforco", "auto"), f"força {cfg.get('esforco')}")
        ferr = cfg.get("ferramentas_liberadas") or []
        extra = f" · 🔧 {', '.join(ferr)}" if ferr else ""
        self.resumo.setText(f"{conexao} · {modelo} · {self.modo.currentText()} · {forca}{extra}")

    def escolher_pasta(self):
        d = QFileDialog.getExistingDirectory(self, "Pasta de trabalho", self.pasta.text())
        if d:
            self.pasta.setText(d)
            self.guardar()

    def guardar(self):
        cfg = self.janela.cfg
        cfg["cwd"] = self.pasta.text().strip()
        antigo, novo = cfg.get("provedor"), self.provedor.currentData()
        if antigo != novo:
            # cada conexão lembra o seu próprio modelo
            # (ex.: "gemma4:26b" no Ollama e vazio = padrão na conta Anthropic)
            cfg[f"modelo_{antigo}"] = self.modelo_atual()
            cfg["provedor"] = novo
            self.sessao = None  # sessão de um provedor não continua no outro
            self.atualizar_modelos(cfg.get(f"modelo_{novo}", "gemma4:26b" if novo == "ollama" else ""))
        modelo_antes = cfg.get("modelo")
        cfg["modelo"] = self.modelo_atual()
        cfg[f"modelo_{novo}"] = cfg["modelo"]
        manter_antes = cfg.get("manter_carregado", True)
        if hasattr(self, "manter"):
            cfg["manter_carregado"] = self.manter.isChecked()
        if (modelo_antes != cfg["modelo"] or antigo != novo or manter_antes != cfg["manter_carregado"]) \
                and hasattr(self.janela, "agendar_aquecimento"):
            self.janela.agendar_aquecimento()
        cfg["modo"] = self.modo.currentData()
        if hasattr(self, "esforco"):
            cfg["esforco"] = self.esforco.currentData()
        if hasattr(self, "checks_ferramentas"):
            cfg["ferramentas_liberadas"] = [n for n, c in self.checks_ferramentas.items() if c.isChecked()]
        nucleo.salvar_config(cfg)
        self.atualizar_resumo()

    def atualizar_modelos(self, escolher=None):
        """
        Preenche a lista de modelos da conexão atual.
        Cada item mostra "nome  —  descrição", mas o que vai para o Claude Code é só o nome
        (guardado no item). 'escolher' = modelo a deixar selecionado.
        """
        atual = self.modelo_atual() if escolher is None else escolher
        if self.janela.cfg["provedor"] != "ollama":
            if ":" in atual:  # nome do Ollama (ex.: gemma4:26b) não existe na Anthropic
                atual = ""
            self.preencher_modelos(nucleo.MODELOS_ANTHROPIC, atual)
            return
        self.preencher_modelos([], atual)
        rodar(self, nucleo.modelos_ollama, self.janela.cfg["ollama_url"],
              ok=lambda lista: self.preencher_modelos(lista, self.modelo_atual()), erro=lambda _: None)

    def preencher_modelos(self, lista, atual):
        self.modelo.blockSignals(True)
        self.modelo.clear()
        for nome, desc in lista:
            rotulo = f"{nome or '(padrão)'}   —   {desc}" if desc else nome
            self.modelo.addItem(rotulo, nome)
        if self.janela.cfg["provedor"] == "ollama" and not lista:
            self.modelo.addItem("(Ollama fechado ou sem modelos — rode `ollama pull <modelo>`)", None)
        self.modelo.setCurrentIndex(-1)
        self.modelo.setEditText(atual)
        self.modelo.blockSignals(False)

    def ao_escolher_modelo(self, indice):
        """Ao clicar num item, a caixa mostra só o nome do modelo (sem a descrição)."""
        nome = self.modelo.itemData(indice)
        if nome is None:
            return
        QTimer.singleShot(0, lambda: (self.modelo.setEditText(nome), self.guardar()))

    def modelo_atual(self):
        texto = self.modelo.currentText().strip()
        i = self.modelo.findText(texto)
        if i >= 0 and self.modelo.itemData(i) is not None:
            return self.modelo.itemData(i)
        return "" if texto.startswith("(") else texto

    def nova_conversa(self):
        if self.trabalho and self.trabalho.isRunning():
            return
        self.sessao = None
        self.blocos.clear()
        self.atual = None
        self.sujo = True
        self.status.setText("Nova conversa.")

    # ---------- desenhar a conversa ----------
    def adicionar(self, tipo, texto):
        self.blocos.append([tipo, texto, ""])  # [tipo, texto, info de tempo/tokens]
        self.sujo = True
        return len(self.blocos) - 1

    def redesenhar(self):
        if not self.sujo:
            return
        self.sujo = False
        barra = self.conversa.verticalScrollBar()
        no_fim = barra.value() >= barra.maximum() - 30
        partes = []
        for tipo, texto, info in self.blocos:
            if tipo == "voce":
                partes.append(f"#### 🧑 Você\n\n{texto}")
            elif tipo == "claude":
                extra = f"  ·  {info}" if info else ""
                # tabelas viram texto alinhado (o Qt apagava o conteúdo das células)
                partes.append(f"#### ✳ Claude{extra}\n\n{tabelas_para_texto(texto) or '…'}")
            elif tipo == "ferramenta":
                partes.append(f"> 🔧 {texto}")
            elif tipo == "resultado":
                partes.append(f"> ↳ {texto}")
            elif tipo == "imagem":
                original, mini = texto.split("|", 1)
                partes.append(f"[![foto]({mini})]({original})  \n*🔍 clique na foto para ampliar*")
            elif tipo == "erro":
                partes.append(f"**⚠ {escapar_html(texto)}**")
            elif "\n" in texto:
                partes.append(escapar_html(texto))          # aviso de várias linhas: sem itálico (o * quebrava)
            else:
                partes.append(f"*{escapar_html(texto)}*")
        self.conversa.setMarkdown("\n\n".join(partes))
        if no_fim:
            barra.setValue(barra.maximum())

    # ---------- enviar / parar ----------
    def enviar(self):
        texto = self.entrada.toPlainText().strip()
        if not texto or (self.trabalho and self.trabalho.isRunning()):
            return
        self.guardar()
        self.entrada.clear()
        self.adicionar("voce", texto)
        self.atual = None
        self.botao_enviar.setEnabled(False)
        self.botao_parar.setEnabled(True)
        # resolve a força: "auto" vira low/medium/high conforme a mensagem
        cfg_envio = dict(self.janela.cfg)
        escolhido = cfg_envio.get("esforco", "auto")
        efetivo = nucleo.escolher_esforco(texto) if escolhido == "auto" else escolhido
        cfg_envio["esforco_efetivo"] = efetivo
        self.forca_txt = NOMES_FORCA[efetivo] + (" (auto)" if escolhido == "auto" else "")
        self.status.setText(f"Claude Code pensando…  •  força: {self.forca_txt}")
        self.inicio_turno = len(self.blocos)   # respostas deste turno começam aqui
        self.t0 = time.monotonic()
        self.cronometro.start(1000)

        self.trabalho = TrabalhoChat(texto, cfg_envio, self.sessao)
        self.trabalho.evento.connect(self.ao_evento)
        self.trabalho.erro.connect(lambda m: (self.adicionar("erro", m), self.fim()))
        self.trabalho.finished.connect(self.fim)
        self.trabalho.start()

    def parar(self):
        if self.trabalho and self.trabalho.isRunning():
            self.parando = True
            self.cronometro.stop()
            self.status.setText("Parando…")
            # parar pode levar alguns segundos (espera o Claude Code fechar): fora da tela, sem congelar
            threading.Thread(target=self.trabalho.parar, daemon=True).start()
            # se mesmo assim não fechar em 15 s, libera a tela (o processo já foi derrubado à força)
            QTimer.singleShot(15000, self.liberar_se_preso)

    def liberar_se_preso(self):
        if self.parando and self.trabalho and self.trabalho.isRunning():
            for sinal in (self.trabalho.evento, self.trabalho.finished):
                try:
                    sinal.disconnect()          # eventos atrasados do turno parado não entram na conversa nova
                except (RuntimeError, TypeError):
                    pass
            self.fim()

    def tique(self):
        if self.t0 is None:
            return
        seg = time.monotonic() - self.t0
        self.status.setText(f"Claude Code pensando… {seg:.0f}s  •  força: {self.forca_txt}")

    def fim(self):
        self.cronometro.stop()
        self.t0 = None
        if getattr(self, "parando", False):
            self.parando = False
            self.status.setText("⏹ Parado. Pode mandar a próxima mensagem.")
        self.botao_enviar.setEnabled(True)
        self.botao_parar.setEnabled(False)

    # ---------- interpretar os eventos do stream-json ----------
    def ao_evento(self, ev):
        tipo = ev.get("type")
        principal = ev.get("parent_tool_use_id") is None  # ignora texto de subagentes

        if tipo == "system" and ev.get("subtype") == "init":
            self.sessao = ev.get("session_id") or self.sessao
            self.modelo_resposta = ev.get("model", "")

        elif tipo == "system" and ev.get("subtype") == "permission_denied":
            self.adicionar("erro", f"Permissão negada: {ev.get('tool_name', 'ferramenta')} "
                                   "(troque o modo de permissão se quiser liberar)")

        elif tipo == "stream_event" and principal:
            e = ev.get("event", {})
            if e.get("type") == "message_start":
                self.atual = self.adicionar("claude", "")
                self.recebeu_delta = False
            elif e.get("type") == "content_block_delta" and e.get("delta", {}).get("type") == "text_delta":
                if self.atual is None:
                    self.atual = self.adicionar("claude", "")
                self.blocos[self.atual][1] += e["delta"].get("text", "")
                self.recebeu_delta = True
                self.sujo = True

        elif tipo == "assistant":
            for bloco in ev.get("message", {}).get("content", []):
                if bloco.get("type") == "text" and principal and not self.recebeu_delta:
                    if self.atual is None or self.blocos[self.atual][1]:
                        self.atual = self.adicionar("claude", "")
                    self.blocos[self.atual][1] = bloco.get("text", "")
                    self.sujo = True
                elif bloco.get("type") == "tool_use":
                    self.adicionar("ferramenta", resumo_ferramenta(bloco))
            self.recebeu_delta = False
            # remove bloco vazio deixado por message_start sem texto
            if self.atual is not None and not self.blocos[self.atual][1]:
                self.blocos.pop(self.atual)
                self.atual = None
                self.sujo = True

        elif tipo == "user":
            conteudo = ev.get("message", {}).get("content", [])
            if isinstance(conteudo, list):
                for bloco in conteudo:
                    if bloco.get("type") == "tool_result":
                        self.adicionar("resultado", resumo_resultado(bloco))
                        for caminho in imagens_do_resultado(bloco):
                            mini = miniatura(caminho)
                            if mini:
                                self.adicionar("imagem", f"{url_arquivo(caminho)}|{url_arquivo(mini)}")
            self.atual = None

        elif tipo == "result":
            self.sessao = ev.get("session_id") or self.sessao
            seg = (ev.get("duration_ms") or 0) / 1000
            if not seg and self.t0 is not None:
                seg = time.monotonic() - self.t0
            self.cronometro.stop()
            self.t0 = None
            self.marcar_info_turno(seg, ev.get("usage") or {})
            custo = ev.get("total_cost_usd")
            extra = f" • US$ {custo:.4f}" if custo and self.janela.cfg["provedor"] == "anthropic" else ""
            if ev.get("is_error"):
                msg = str(ev.get("result") or ev.get("subtype"))
                # não repete o erro se ele já apareceu como texto do Claude
                if not any(t == "claude" and msg.strip() in b for t, b, _ in self.blocos[-3:]):
                    self.adicionar("erro", msg)
                self.dica_de_erro(msg)
            forca = f"  •  força: {self.forca_txt}" if getattr(self, "forca_txt", "") else ""
            self.status.setText(f"Pronto em {seg:.1f}s{extra}{forca}  •  sessão {str(self.sessao)[:8]}")

        elif tipo == "painel_texto":
            self.adicionar("info", ev.get("texto", ""))

        elif tipo == "painel_fim":
            if getattr(self, "parando", False):
                pass        # você clicou em Parar: o código de saída "com erro" é esperado, não é problema
            elif ev.get("codigo") not in (0, None):
                msg = ev.get("stderr") or f"O Claude Code saiu com código {ev.get('codigo')}."
                if self.janela.cfg["provedor"] == "ollama" and "ECONNREFUSED" in msg:
                    msg += "\n\nO Ollama está aberto?"
                if not any(msg.strip()[:80] in b for _, b, _ in self.blocos[-4:]):
                    self.adicionar("erro", msg)
                self.dica_de_erro(msg)

    def marcar_info_turno(self, seg, uso):
        """Coloca '⏱ 3,8 s · 🔢 12,3 mil tokens (↑ entrada · ↓ saída)' do lado do 1º “Claude” do turno."""
        entrada = sum(int(uso.get(k) or 0) for k in
                      ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        saida = int(uso.get("output_tokens") or 0)
        partes = [f"⏱ {formatar_tempo(seg)}"]
        if entrada or saida:
            partes.append(f"🔢 {formatar_tokens(entrada + saida)} tokens "
                          f"(↑ {formatar_tokens(entrada)} lidos · ↓ {formatar_tokens(saida)} escritos)")
        if getattr(self, "forca_txt", ""):
            partes.append(f"força {self.forca_txt}")
        info = "  ·  ".join(partes)
        inicio = getattr(self, "inicio_turno", 0)
        alvo = next((i for i in range(inicio, len(self.blocos)) if self.blocos[i][0] == "claude"), None)
        if alvo is None:
            alvo = self.adicionar("claude", "")
        self.blocos[alvo][2] = info
        self.sujo = True

    def dica_de_erro(self, msg):
        """Explica em português os erros mais comuns de configuração."""
        provedor = self.janela.cfg["provedor"]
        if provedor == "anthropic" and ("unrecognized_model" in msg or "authenticate" in msg.lower()):
            self.adicionar("info", "💡 A Conexão está em “Conta Anthropic”. Se você usa o Ollama, "
                                   "troque para “Ollama (local)” e clique em “Nova conversa”.")
        elif "effort" in msg.lower():
            self.adicionar("info", "💡 Esse modelo não aceita esse nível de força. Troque “Força” para "
                                   "Automática, Baixa, Média ou Alta.")
        elif provedor == "ollama" and ("not found" in msg.lower() or "unrecognized_model" in msg):
            self.adicionar("info", "💡 Esse modelo não está no Ollama. Escolha um da lista ou baixe com "
                                   "`ollama pull <modelo>`.")
        elif provedor == "ollama" and ("ECONNREFUSED" in msg or "connect" in msg.lower()):
            self.adicionar("info", "💡 Não consegui falar com o Ollama. Abra o app do Ollama e tente de novo.")


def formatar_tokens(n):
    """1234 -> '1,2 mil'   |   850 -> '850'"""
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f} mi".replace(".", ",")
    if n >= 1000:
        return f"{n / 1000:.1f} mil".replace(".", ",")
    return str(n)


def formatar_tempo(seg):
    if seg >= 60:
        return f"{int(seg // 60)} min {int(seg % 60)} s"
    return f"{seg:.1f} s".replace(".", ",")


NOMES_FORCA = {"low": "baixa", "medium": "média", "high": "alta", "xhigh": "muito alta", "max": "máxima"}


def resumo_ferramenta(bloco):
    nome = bloco.get("name", "?")
    ent = bloco.get("input", {}) or {}
    for chave in ("file_path", "command", "pattern", "url", "skill", "description", "path", "query"):
        if ent.get(chave):
            valor = str(ent[chave]).replace("\n", " ")[:160]
            return f"**{nome}** `{valor}`"
    return f"**{nome}**"


# ------------------------------------------------------------
# Fotos que as ferramentas devolvem (ex.: mcp__blender__look)
# ------------------------------------------------------------
PASTA_FOTOS = Path.home() / ".painel-claude-code" / "fotos"
_MARCA_IMAGEM = re.compile(r"\[Image: source: ([^\]]+)\]")


def imagens_do_resultado(bloco):
    """
    Acha as fotos de um tool_result. Vêm de dois jeitos:
      • embutida: {"type": "image", "source": {"type": "base64", "data": ...}} → salva em arquivo
      • aviso:    "[Image: source: C:\\...\\mcp-blender-blob-....png]" → usa o arquivo direto
    """
    achadas = []
    c = bloco.get("content")
    itens = c if isinstance(c, list) else [{"type": "text", "text": str(c or "")}]
    for item in itens:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "image":
            fonte = item.get("source") or {}
            if fonte.get("type") == "base64" and fonte.get("data"):
                import base64
                import hashlib
                bruto = base64.b64decode(fonte["data"])
                ext = ".jpg" if "jpeg" in (fonte.get("media_type") or "") else ".png"
                PASTA_FOTOS.mkdir(parents=True, exist_ok=True)
                arq = PASTA_FOTOS / (hashlib.sha1(bruto).hexdigest()[:16] + ext)
                if not arq.exists():
                    arq.write_bytes(bruto)
                achadas.append(str(arq))
        elif item.get("type") == "text":
            for caminho in _MARCA_IMAGEM.findall(item.get("text") or ""):
                caminho = caminho.strip()
                if Path(caminho).is_file():
                    achadas.append(caminho)
    return achadas


def miniatura(caminho, largura=360):
    """Cria (uma vez) uma cópia pequena da foto para mostrar na conversa."""
    import hashlib
    from PySide6.QtGui import QImage
    try:
        PASTA_FOTOS.mkdir(parents=True, exist_ok=True)
        nome = hashlib.sha1(str(caminho).encode("utf-8")).hexdigest()[:16]
        mini = PASTA_FOTOS / f"mini_{nome}.png"
        if not mini.exists():
            img = QImage(str(caminho))
            if img.isNull():
                return None
            if img.width() > largura:
                img = img.scaledToWidth(largura, Qt.SmoothTransformation)
            img.save(str(mini))
        return str(mini)
    except Exception:  # noqa: BLE001
        return None


# ============================================================
# TABELAS → texto alinhado
# O leitor de Markdown do Qt se perde nas tabelas: guarda só o que está
# entre `crases` e apaga o resto das células. Então, antes de mostrar,
# cada tabela vira um bloco de código com as colunas alinhadas.
# ============================================================
_SEPARADOR = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")


def _celulas(linha):
    """'| a | b |' → ['a', 'b'], sem crases nem negrito."""
    linha = linha.strip()
    if linha.startswith("|"):
        linha = linha[1:]
    if linha.endswith("|"):
        linha = linha[:-1]
    partes = re.split(r"(?<!\\)\|", linha)
    return [p.strip().replace("\\|", "|").replace("`", "").replace("**", "") for p in partes]


def _desenhar_tabela(linhas):
    """Lista de linhas da tabela → bloco de código com colunas alinhadas."""
    corpo = [_celulas(l) for l in linhas if not _SEPARADOR.match(l)]
    n = max(len(c) for c in corpo)
    corpo = [c + [""] * (n - len(c)) for c in corpo]
    larg = [max(len(c[i]) for c in corpo) for i in range(n)]
    saida = []
    for k, c in enumerate(corpo):
        saida.append(" │ ".join(c[i].ljust(larg[i]) for i in range(n)).rstrip())
        if k == 0:  # linha embaixo do cabeçalho
            saida.append("─┼─".join("─" * larg[i] for i in range(n)))
    return ["```"] + saida + ["```"]


def tabelas_para_texto(md):
    """Troca as tabelas do Markdown por blocos alinhados (ignora as que já estão dentro de ```)."""
    if not md or "|" not in md:
        return md
    linhas = md.split("\n")
    saida, i, em_codigo = [], 0, False
    while i < len(linhas):
        l = linhas[i]
        if l.strip().startswith("```"):
            em_codigo = not em_codigo
        # começo de tabela: linha com | seguida da linha separadora |---|
        if (not em_codigo and "|" in l and i + 1 < len(linhas)
                and _SEPARADOR.match(linhas[i + 1])):
            bloco = []
            while i < len(linhas) and "|" in linhas[i] and linhas[i].strip():
                bloco.append(linhas[i])
                i += 1
            saida.extend(_desenhar_tabela(bloco))
            continue
        saida.append(l)
        i += 1
    return "\n".join(saida)


def url_arquivo(caminho):
    """Caminho → file:///… com espaços e parênteses codificados (o Markdown não se perde)."""
    return QUrl.fromLocalFile(str(caminho)).toString(QUrl.FullyEncoded)


# escapa < > & antes de ir pro setMarkdown: HTML cru (ex.: README com <p align="center">)
# fazia o QTextBrowser apagar o resto da conversa e só sobrava o texto entre crases
def escapar_html(texto):
    return texto.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def resumo_resultado(bloco):
    c = bloco.get("content")
    if isinstance(c, list):
        partes = []
        for x in c:
            if isinstance(x, dict) and x.get("type") == "text":
                partes.append(x.get("text", ""))
            elif isinstance(x, dict) and x.get("type") == "image":
                partes.append("📷 foto")
        c = " ".join(partes)
    texto = _MARCA_IMAGEM.sub("📷 foto", str(c or "")).replace("\n", " ").strip()
    texto = (texto[:220] + "…") if len(texto) > 220 else texto
    return ("❌ " if bloco.get("is_error") else "") + (escapar_html(texto) or "(ok)")


# ============================================================
# 6. PÁGINA: SKILLS INSTALADAS
# ============================================================
class PaginaSkills(QWidget):
    def __init__(self, janela):
        super().__init__()
        self.janela = janela
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)

        t = QLabel("Skills instaladas")
        t.setObjectName("titulo")
        lay.addWidget(t)

        linha = QHBoxLayout()
        self.r_pessoal = QRadioButton("Pessoais")
        self.r_pessoal.setToolTip("Valem em qualquer pasta (~/.claude/skills)")
        self.r_projeto = QRadioButton("Do projeto")
        self.r_projeto.setToolTip("Só na pasta de trabalho (<pasta>/.claude/skills)")
        self.r_pessoal.setChecked(True)
        grupo = QButtonGroup(self)
        grupo.addButton(self.r_pessoal)
        grupo.addButton(self.r_projeto)
        self.r_pessoal.toggled.connect(self.atualizar)
        linha.addWidget(self.r_pessoal)
        linha.addWidget(self.r_projeto)
        linha.addStretch()
        lay.addLayout(linha)

        self.caminho = QLabel()
        self.caminho.setObjectName("sub")
        self.caminho.setWordWrap(True)
        self.caminho.setMinimumWidth(10)
        self.caminho.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.caminho)

        self.lista = QListWidget()
        self.lista.setWordWrap(True)
        self.lista.itemDoubleClicked.connect(lambda _: self.editar())
        lay.addWidget(self.lista, 1)

        botoes = QGridLayout()   # 3 colunas: cabe mesmo com a janela estreita
        for i, (rotulo, func, nome_obj) in enumerate([
                ("Nova skill", self.nova, "primario"), ("Editar", self.editar, ""),
                ("Apagar", self.apagar, "perigo"), ("Abrir pasta", self.abrir, ""),
                ("Recarregar lista", self.atualizar, ""), ("🔄 Atualizar skills", self.procurar_atualizacoes, "primario")]):
            b = QPushButton(rotulo)
            if nome_obj:
                b.setObjectName(nome_obj)
            b.clicked.connect(func)
            botoes.addWidget(b, i // 3, i % 3)
            if func == self.procurar_atualizacoes:
                self.botao_upd = b
                b.setToolTip("Compara as suas skills com as do repositório do Painel no GitHub\n"
                             "e instala as versões novas.")
        lay.addLayout(botoes)
        self.remotas = {}            # nome -> versão no GitHub (depois de procurar)

        aviso = QLabel("Skills novas valem na próxima mensagem. Numa sessão aberta no terminal, use /reload-skills.")
        aviso.setWordWrap(True)
        aviso.setMinimumWidth(10)
        aviso.setObjectName("sub")
        lay.addWidget(aviso)

    def escopo(self):
        return "projeto" if self.r_projeto.isChecked() else "pessoal"

    def atualizar(self):
        self.lista.clear()
        try:
            skills, pasta = nucleo.listar_skills(self.escopo(), self.janela.cfg["cwd"])
        except Exception as e:  # noqa: BLE001
            self.caminho.setText(str(e))
            return
        self.pasta_atual = pasta
        self.caminho.setText(f"📁 {pasta}   —   {len(skills)} skill(s)")
        for s in skills:
            desc = s["descricao"] or "(sem description)"
            ver = f"v{s['versao']}" if s["versao"] else "sem versão"
            rem = self.remotas.get(s["pasta"])
            if rem and nucleo._numeros_versao(rem) > nucleo._numeros_versao(s["versao"]):
                ver += f"   🔄 v{rem} disponível"
            elif rem:
                ver += "   ✅ em dia"
            item = QListWidgetItem(f"{s['nome']}   ·   {ver}\n{desc}\n{s['arquivos']} arquivo(s)")
            item.setData(Qt.UserRole, s["pasta"])
            self.lista.addItem(item)
        if not skills:
            self.lista.addItem("Nenhuma skill aqui ainda. Vá em “Instalar” ou clique em “Nova skill”.")

    def procurar_atualizacoes(self):
        """Procura versões novas das skills no GitHub do Painel e oferece instalar."""
        escopo, cwd = self.escopo(), self.janela.cfg["cwd"]
        self.botao_upd.setEnabled(False)
        self.caminho.setText("Procurando atualizações das skills no GitHub…")

        def pronto(res):
            self.botao_upd.setEnabled(True)
            v, lista = res
            self.remotas = {x["nome"]: x["remota"] for x in lista}
            self.atualizar()
            # gerais: atualiza e instala as novas · de projeto: só atualiza as que já estão instaladas
            pendentes = [x for x in lista if x["estado"] == "atualizar"
                         or (x["estado"] == "nova" and x["grupo"] == "geral")]
            linhas = []
            for grupo, titulo in (("geral", "GERAIS"), ("projeto", "DE PROJETO")):
                do_grupo = [x for x in lista if x["grupo"] == grupo]
                if not do_grupo:
                    continue
                linhas.append(("\n" if linhas else "") + titulo)
                for x in do_grupo:
                    if x["estado"] == "atualizar":
                        linhas.append(f"🔄  {x['nome']}:  v{x['local'] or '?'}  →  v{x['remota'] or '?'}")
                    elif x["estado"] == "nova" and grupo == "geral":
                        linhas.append(f"➕  {x['nome']}:  v{x['remota'] or '?'}  (não instalada)")
                    elif x["estado"] == "nova":
                        linhas.append(f"·  {x['nome']}:  v{x['remota'] or '?'}  (não instalada — instale pela aba Instalar)")
                    else:
                        linhas.append(f"✅  {x['nome']}:  v{x['local'] or '?'}  (em dia)")
            if not pendentes:
                v.limpar()
                QMessageBox.information(self, "Skills", "Todas as skills estão em dia.\n\n" + "\n".join(linhas))
                return
            r = QMessageBox.question(self, "Atualizar skills",
                                     "\n".join(linhas) + f"\n\nInstalar {len(pendentes)} skill(s) agora?")
            try:
                if r == QMessageBox.Yes:
                    feitas = v.instalar([x["id"] for x in pendentes], escopo, cwd, sobrescrever=True)
                    QMessageBox.information(self, "Skills", "Atualizadas: " + ", ".join(feitas) +
                                            "\n\nValem a partir da próxima mensagem.")
            except Exception as e:  # noqa: BLE001
                QMessageBox.warning(self, "Erro", str(e))
            finally:
                v.limpar()
                self.atualizar()

        def falhou(msg):
            self.botao_upd.setEnabled(True)
            self.atualizar()
            QMessageBox.warning(self, "Skills", f"Não consegui verificar no GitHub:\n{msg}")
        rodar(self, nucleo.verificar_skills, escopo, cwd, ok=pronto, erro=falhou)

    def selecionada(self):
        item = self.lista.currentItem()
        nome = item.data(Qt.UserRole) if item else None
        if not nome:
            QMessageBox.information(self, "Skills", "Selecione uma skill na lista.")
        return nome

    def nova(self):
        modelo = ("---\nname: minha-skill\ndescription: Use quando o usuário pedir ...\n---\n\n"
                  "# Minha skill\n\n## Passo a passo\n1. \n")
        dlg = EditorSkill(self, self.janela.cfg, "minha-skill", modelo)
        dlg.definir_escopo(self.escopo())
        if dlg.exec():
            self.atualizar()

    def editar(self):
        nome = self.selecionada()
        if not nome:
            return
        try:
            conteudo = nucleo.ler_skill(self.escopo(), self.janela.cfg["cwd"], nome)
        except Exception as e:  # noqa: BLE001
            return QMessageBox.warning(self, "Erro", str(e))
        dlg = EditorSkill(self, self.janela.cfg, nome, conteudo, editando=True)
        dlg.definir_escopo(self.escopo())
        if dlg.exec():
            self.atualizar()

    def apagar(self):
        nome = self.selecionada()
        if not nome:
            return
        r = QMessageBox.question(self, "Apagar skill", f"Apagar a skill '{nome}' e todos os arquivos dela?")
        if r == QMessageBox.Yes:
            try:
                nucleo.apagar_skill(self.escopo(), self.janela.cfg["cwd"], nome)
            except Exception as e:  # noqa: BLE001
                QMessageBox.warning(self, "Erro", str(e))
            self.atualizar()

    def abrir(self):
        try:
            abrir_pasta(nucleo.pasta_skills(self.escopo(), self.janela.cfg["cwd"]))
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Erro", str(e))


# ============================================================
# 7. PÁGINA: INSTALAR SKILLS
# ============================================================
class PaginaInstalar(QWidget):
    def __init__(self, janela):
        super().__init__()
        self.janela = janela
        self.varredura = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)

        t = QLabel("Instalar skills")
        t.setObjectName("titulo")
        lay.addWidget(t)

        destino = QHBoxLayout()
        destino.addWidget(QLabel("Instalar em:"))
        self.escopo = QComboBox()
        self.escopo.addItems(["Pessoal (todas as pastas)", "Só no projeto atual"])
        caixa_encolhivel(self.escopo, 8)
        destino.addWidget(self.escopo)
        self.sobrescrever = QCheckBox("Substituir se já existir")
        destino.addWidget(self.sobrescrever)
        destino.addStretch()
        lay.addLayout(destino)

        # --- modelos prontos ---
        g1 = QGroupBox("Modelos prontos (abre no editor antes de salvar)")
        grade = QGridLayout(g1)
        for i, m in enumerate(MODELOS):
            b = QPushButton(f"{m['titulo']}\n[{m['categoria']}]")
            b.setMinimumHeight(52)
            b.clicked.connect(lambda _=False, m=m: self.abrir_modelo(m["nome"], m["conteudo"]))
            grade.addWidget(b, i // 2, i % 2)
        lay.addWidget(g1)

        # --- gerar com o Claude ---
        g2 = QGroupBox("Criar skill nova com o Claude Code")
        l2 = QHBoxLayout(g2)
        self.pedido = QLineEdit()
        self.pedido.setPlaceholderText("ex.: skill para modelar motores no Blender em escala real, com peças separadas por coleção")
        l2.addWidget(self.pedido, 1)
        self.botao_gerar = QPushButton("Gerar")
        self.botao_gerar.setObjectName("primario")
        self.botao_gerar.clicked.connect(self.gerar)
        l2.addWidget(self.botao_gerar)
        lay.addWidget(g2)

        # --- GitHub ---
        g3 = QGroupBox("Do GitHub (repositório ou pasta de uma skill)")
        l3 = QVBoxLayout(g3)
        linha = QHBoxLayout()
        self.url = QLineEdit()
        self.url.setPlaceholderText("https://github.com/dono/repo   ou   …/tree/main/skills/nome-da-skill")
        linha.addWidget(self.url, 1)
        l3.addLayout(linha)
        linha_b = QHBoxLayout()
        exemplo = QPushButton("Exemplo: anthropics/skills")
        exemplo.clicked.connect(lambda: self.url.setText("https://github.com/anthropics/skills"))
        linha_b.addWidget(exemplo)
        linha_b.addStretch()
        self.botao_procurar = QPushButton("Procurar skills")
        self.botao_procurar.clicked.connect(self.procurar)
        linha_b.addWidget(self.botao_procurar)
        l3.addLayout(linha_b)
        self.achadas = QListWidget()
        self.achadas.setMinimumHeight(140)
        l3.addWidget(self.achadas)
        linha2 = QHBoxLayout()
        marcar = QPushButton("Marcar todas")
        marcar.clicked.connect(lambda: self.marcar_todas(True))
        linha2.addWidget(marcar)
        linha2.addStretch()
        self.botao_instalar_gh = QPushButton("Instalar marcadas")
        self.botao_instalar_gh.setObjectName("primario")
        self.botao_instalar_gh.clicked.connect(self.instalar_github)
        linha2.addWidget(self.botao_instalar_gh)
        l3.addLayout(linha2)
        lay.addWidget(g3, 1)

        # --- arquivo ---
        g4 = QGroupBox("De um arquivo .zip ou .skill")
        l4 = QHBoxLayout(g4)
        texto_arq = QLabel("Pacotes de skill baixados (como os que o Claude manda) entram aqui.")
        texto_arq.setWordWrap(True)
        texto_arq.setMinimumWidth(10)
        l4.addWidget(texto_arq, 1)
        l4.addStretch()
        b = QPushButton("Escolher arquivo…")
        b.clicked.connect(self.instalar_arquivo)
        l4.addWidget(b)
        lay.addWidget(g4)

        self.status = QLabel("")
        self.status.setObjectName("sub")
        lay.addWidget(self.status)

    def escopo_escolhido(self):
        return "projeto" if self.escopo.currentIndex() == 1 else "pessoal"

    def depois_de_instalar(self, nomes):
        self.status.setText(f"✅ Instalada(s): {', '.join(nomes)}")
        self.janela.pag_skills.atualizar()

    # ---------- modelos e geração ----------
    def abrir_modelo(self, nome, conteudo):
        dlg = EditorSkill(self, self.janela.cfg, nome, conteudo)
        dlg.definir_escopo(self.escopo_escolhido())
        if dlg.exec():
            self.depois_de_instalar([dlg.nome.text()])

    def gerar(self):
        pedido = self.pedido.text().strip()
        if not pedido:
            return
        self.botao_gerar.setEnabled(False)
        self.status.setText("O Claude Code está escrevendo a skill… (modelos locais podem demorar)")

        def pronto(res):
            self.botao_gerar.setEnabled(True)
            self.status.setText("Rascunho pronto — revise e salve.")
            conteudo, nome = res
            self.abrir_modelo(nome, conteudo)

        def falhou(msg):
            self.botao_gerar.setEnabled(True)
            self.status.setText("")
            QMessageBox.warning(self, "Não deu para gerar", msg)
        rodar(self, nucleo.gerar_skill, pedido, dict(self.janela.cfg), ok=pronto, erro=falhou)

    # ---------- GitHub ----------
    def procurar(self):
        url = self.url.text().strip()
        if not url:
            return
        if self.varredura:
            self.varredura.limpar()
            self.varredura = None
        self.achadas.clear()
        self.botao_procurar.setEnabled(False)
        self.status.setText("Baixando o repositório…")

        def pronto(v):
            self.botao_procurar.setEnabled(True)
            self.varredura = v
            for s in v.skills:
                item = QListWidgetItem(f"{s['nome']}  —  {s['descricao'][:140] or '(sem description)'}")
                item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
                item.setCheckState(Qt.Checked if len(v.skills) == 1 else Qt.Unchecked)
                item.setData(Qt.UserRole, s["id"])
                self.achadas.addItem(item)
            self.status.setText(f"{len(v.skills)} skill(s) encontrada(s). Marque as que quer instalar.")

        def falhou(msg):
            self.botao_procurar.setEnabled(True)
            self.status.setText("")
            QMessageBox.warning(self, "GitHub", msg)
        rodar(self, nucleo.VarreduraGitHub, url, ok=pronto, erro=falhou)

    def marcar_todas(self, marcar):
        for i in range(self.achadas.count()):
            self.achadas.item(i).setCheckState(Qt.Checked if marcar else Qt.Unchecked)

    def instalar_github(self):
        if not self.varredura:
            return
        ids = [self.achadas.item(i).data(Qt.UserRole) for i in range(self.achadas.count())
               if self.achadas.item(i).checkState() == Qt.Checked]
        if not ids:
            return QMessageBox.information(self, "GitHub", "Marque pelo menos uma skill.")
        try:
            nomes = self.varredura.instalar(ids, self.escopo_escolhido(), self.janela.cfg["cwd"],
                                            self.sobrescrever.isChecked())
            self.depois_de_instalar(nomes)
        except FileExistsError as e:
            QMessageBox.warning(self, "Já existe", f"{e}\nMarque “Substituir se já existir” para trocar.")
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Erro", str(e))

    # ---------- arquivo ----------
    def instalar_arquivo(self):
        arq, _ = QFileDialog.getOpenFileName(self, "Pacote de skill", str(Path.home()),
                                             "Skills (*.zip *.skill);;Todos (*)")
        if not arq:
            return
        try:
            nomes = nucleo.instalar_arquivo(arq, self.escopo_escolhido(), self.janela.cfg["cwd"],
                                            self.sobrescrever.isChecked())
            self.depois_de_instalar(nomes)
        except FileExistsError as e:
            QMessageBox.warning(self, "Já existe", f"{e}\nMarque “Substituir se já existir” para trocar.")
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Erro", str(e))


# ============================================================
# 8. PÁGINA: PLUGINS
# ============================================================
class PaginaPlugins(QWidget):
    def __init__(self, janela):
        super().__init__()
        self.janela = janela
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        t = QLabel("Plugins e marketplaces")
        t.setObjectName("titulo")
        lay.addWidget(t)
        sub = QLabel("Plugins podem trazer várias skills juntas. Aqui você roda `claude plugin …` sem abrir o terminal.")
        sub.setObjectName("sub")
        sub.setWordWrap(True)
        lay.addWidget(sub)

        linha = QHBoxLayout()
        linha.addWidget(QLabel("claude plugin"))
        self.args = QLineEdit()
        self.args.setPlaceholderText("ex.: marketplace add anthropics/skills")
        self.args.returnPressed.connect(self.executar)
        linha.addWidget(self.args, 1)
        self.botao = QPushButton("Executar")
        self.botao.setObjectName("primario")
        self.botao.clicked.connect(self.executar)
        linha.addWidget(self.botao)
        lay.addLayout(linha)

        rapidos = QHBoxLayout()
        for rotulo, comando in [("Ajuda", "--help"),
                                ("+ anthropics/skills", "marketplace add anthropics/skills"),
                                ("Marketplaces", "marketplace list")]:
            b = QPushButton(rotulo)
            b.clicked.connect(lambda _=False, c=comando: (self.args.setText(c), self.executar()))
            rapidos.addWidget(b)
        rapidos.addStretch()
        lay.addLayout(rapidos)

        self.saida = QPlainTextEdit()
        self.saida.setReadOnly(True)
        self.saida.setFont(MONO)
        lay.addWidget(self.saida, 1)

    def executar(self):
        args = self.args.text().split()
        if not args:
            return
        self.botao.setEnabled(False)
        self.saida.appendPlainText(f"$ claude plugin {' '.join(args)}")

        def pronto(res):
            codigo, texto = res
            self.saida.appendPlainText(texto + f"\n[saiu com código {codigo}]\n")
            self.botao.setEnabled(True)

        def falhou(msg):
            self.saida.appendPlainText(f"erro: {msg}\n")
            self.botao.setEnabled(True)
        rodar(self, nucleo.rodar_plugin, args, dict(self.janela.cfg), ok=pronto, erro=falhou)


# ============================================================
# 9. JANELA PRINCIPAL
# ============================================================
class JanelaPrincipal(QMainWindow):
    def __init__(self):
        super().__init__()
        self.cfg = nucleo.carregar_config()
        if not Path(self.cfg["cwd"]).is_dir():
            self.cfg["cwd"] = str(Path.home())
        self.setWindowTitle("Painel Claude Code")
        self.resize(1180, 780)
        self.setMinimumSize(480, 380)

        fundo = QWidget()
        fundo.setObjectName("fundo")
        self.setCentralWidget(fundo)
        lay = QHBoxLayout(fundo)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        # --- barra lateral ---
        barra = QFrame()
        barra.setObjectName("barra")
        barra.setFixedWidth(210)
        self.barra = barra
        self.compacta = False
        lb = QVBoxLayout(barra)
        lb.setContentsMargins(0, 18, 0, 12)
        linha_logo = QHBoxLayout()
        linha_logo.setContentsMargins(16, 0, 0, 12)
        figura = QLabel()
        figura.setPixmap(QPixmap(str(icone.caminhos()[1])).scaled(
            30, 30, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        linha_logo.addWidget(figura)
        logo = QLabel("<b style='font-size:12pt'>Claude Code</b>")
        self.logo_texto = logo
        linha_logo.addWidget(logo, 1)
        lb.addLayout(linha_logo)
        self.menu = QListWidget()
        self.menu.setObjectName("menu")
        self.menu.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.menu.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nomes_menu = ["💬  Chat", "🧩  Skills", "⬇  Instalar", "🔌  Plugins"]
        for nome in self.nomes_menu:
            self.menu.addItem(nome)
        lb.addWidget(self.menu, 1)
        self.botao_update = QPushButton()
        self.texto_update(f"🔄  Atualizar (v{atualizador.versao_local()})")
        self.botao_update.clicked.connect(lambda: self.procurar_atualizacao(manual=True))
        lb.addWidget(self.botao_update)
        lb.addSpacing(8)
        self.ollama_info = QLabel("")
        self.ollama_info.setObjectName("sub")
        self.ollama_info.setWordWrap(True)
        self.ollama_info.setContentsMargins(14, 0, 10, 4)
        lb.addWidget(self.ollama_info)
        self.info = QLabel("Procurando o Claude Code…")
        self.info.setObjectName("sub")
        self.info.setWordWrap(True)
        self.info.setContentsMargins(14, 0, 10, 0)
        lb.addWidget(self.info)
        lay.addWidget(barra)

        # --- páginas ---
        self.paginas = QStackedWidget()
        self.pag_chat = PaginaChat(self)
        self.pag_skills = PaginaSkills(self)
        self.pag_instalar = PaginaInstalar(self)
        self.pag_plugins = PaginaPlugins(self)
        self.paginas.addWidget(self.pag_chat)
        for p in (self.pag_skills, self.pag_instalar, self.pag_plugins):
            rolagem = QScrollArea()
            rolagem.setWidget(p)
            rolagem.setWidgetResizable(True)
            rolagem.setFrameShape(QFrame.NoFrame)
            rolagem.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: #141413; }")
            self.paginas.addWidget(rolagem)
        lay.addWidget(self.paginas, 1)

        self.menu.currentRowChanged.connect(self.trocar_pagina)
        self.menu.setCurrentRow(0)

        # tamanho da tela: zoom (Ctrl+= / Ctrl+- / Ctrl+0) e janela lembrada
        self.zoom = int(self.cfg.get("zoom", 10))
        QShortcut(QKeySequence("Ctrl+="), self, activated=lambda: self.mudar_zoom(+1))
        QShortcut(QKeySequence("Ctrl++"), self, activated=lambda: self.mudar_zoom(+1))
        QShortcut(QKeySequence("Ctrl+-"), self, activated=lambda: self.mudar_zoom(-1))
        QShortcut(QKeySequence("Ctrl+0"), self, activated=lambda: self.mudar_zoom(0))
        geometria = self.cfg.get("janela")
        if geometria:
            try:
                self.restoreGeometry(QByteArray.fromBase64(geometria.encode("ascii")))
            except Exception:  # noqa: BLE001
                pass
        self.pag_skills.atualizar()
        rodar(self, self.checar_claude, ok=self.info.setText, erro=self.info.setText)

        # mostra as novidades uma vez, logo depois de uma atualização
        novidades = self.cfg.pop("novidades", None)
        if novidades:
            nucleo.salvar_config(self.cfg)
            self.pag_chat.adicionar("info", f"✨ Atualizado para a versão {novidades[0]}!\n\n{novidades[1]}")
        if os.name == "nt" and not self.cfg.get("atalhos_criados"):
            rodar(self, icone.criar_atalhos, str(Path(__file__).resolve()), str(icone.caminhos()[0]),
                  ok=self.atalhos_prontos, erro=lambda _: None)
        if self.cfg.get("auto_atualizar", True):
            QTimer.singleShot(1500, self.procurar_atualizacao)

        # Ollama: aquecer ao abrir, manter carregado e mostrar o estado
        self.aquecendo = False
        self.espera_aquecer = QTimer(self, singleShot=True, interval=2000, timeout=self.aquecer_modelo)
        self.manter_vivo = QTimer(self, interval=4 * 60 * 1000, timeout=self.renovar_modelo)
        self.manter_vivo.start()
        self.olhar_ollama = QTimer(self, interval=20 * 1000, timeout=self.atualizar_ollama_info)
        self.olhar_ollama.start()
        QTimer.singleShot(800, self.aquecer_modelo)

    # ---------- Ollama: aquecer / manter / liberar ----------
    def usando_ollama(self):
        return self.cfg.get("provedor") == "ollama" and bool((self.cfg.get("modelo") or "").strip())

    def agendar_aquecimento(self):
        self.espera_aquecer.start()   # espera 2 s: se você trocar várias vezes, aquece só a última

    def aquecer_modelo(self):
        if not self.usando_ollama():
            self.ollama_info.setText("")
            return
        if not self.cfg.get("manter_carregado", True):
            if getattr(self, "modelo_aquecido", None):
                rodar(self, nucleo.ollama_liberar, self.cfg["ollama_url"], self.modelo_aquecido,
                      erro=lambda _: None)
                self.modelo_aquecido = None
            self.atualizar_ollama_info()
            return
        if self.aquecendo:
            return self.agendar_aquecimento()
        self.aquecendo = True
        modelo = self.cfg["modelo"]
        anterior = getattr(self, "modelo_aquecido", None)
        if anterior and anterior != modelo:
            # troca de modelo: tira o antigo da placa de vídeo antes de carregar o novo
            rodar(self, nucleo.ollama_liberar, self.cfg["ollama_url"], anterior, erro=lambda _: None)
        self.modelo_aquecido = modelo
        self.ollama_info.setText(f"🔥 Aquecendo {modelo}…\n(a 1ª vez demora; pode ir digitando)")

        def pronto(seg):
            self.aquecendo = False
            self.ollama_info.setText(f"✅ {modelo} pronto (aquecido em {formatar_tempo(seg)})")
            QTimer.singleShot(3000, self.atualizar_ollama_info)

        def falhou(msg):
            self.aquecendo = False
            self.ollama_info.setText(f"⚠ Não consegui aquecer o modelo.\nO Ollama está aberto?\n({msg[:80]})")
        rodar(self, nucleo.aquecer, dict(self.cfg), ok=pronto, erro=falhou)

    def renovar_modelo(self):
        """A cada 4 min pede para o Ollama não descarregar o modelo."""
        if self.usando_ollama() and self.cfg.get("manter_carregado", True) and not self.aquecendo:
            rodar(self, nucleo.ollama_manter, self.cfg["ollama_url"], self.cfg["modelo"], erro=lambda _: None)

    def atualizar_ollama_info(self):
        if not self.usando_ollama() or self.aquecendo:
            if not self.usando_ollama():
                self.ollama_info.setText("")
            return

        def mostrar(lista):
            if self.aquecendo:
                return
            if lista is None:
                return self.ollama_info.setText("⚠ Ollama fechado")
            alvo = next((m for m in lista if m["nome"] == self.cfg["modelo"]), None)
            if not alvo:
                return self.ollama_info.setText(f"💤 {self.cfg['modelo']} descarregado\n"
                                                "(a próxima mensagem vai demorar)")
            ctx = f" · contexto {formatar_tokens(alvo['contexto'])}" if alvo.get("contexto") else ""
            txt = f"🧠 {alvo['nome']} na memória\n{alvo['gpu_pct']}% na GPU{ctx}"
            if alvo["gpu_pct"] < 100:
                txt += f"\n⚠ {100 - alvo['gpu_pct']}% está na CPU (lento). Diminua o contexto no Ollama."
            self.ollama_info.setText(txt)
        rodar(self, nucleo.ollama_status, self.cfg["ollama_url"], ok=mostrar, erro=lambda _: None)

    def atalhos_prontos(self, deu_certo):
        if deu_certo:
            self.cfg["atalhos_criados"] = True
            nucleo.salvar_config(self.cfg)
            self.pag_chat.adicionar("info", "📌 Criei o atalho “Painel Claude Code” com o ícone novo na "
                                            "Área de Trabalho e no Menu Iniciar. Pode abrir por ele "
                                            "(sem o aviso do .bat) e fixar na barra de tarefas.")

    # ---------- atualização automática ----------
    def procurar_atualizacao(self, manual=False):
        self.botao_update.setEnabled(False)
        self.texto_update("🔄  Procurando…")

        def resultado(achou):
            if not achou:
                self.botao_update.setEnabled(True)
                self.texto_update(f"🔄  Atualizar (v{atualizador.versao_local()})")
                if manual:
                    QMessageBox.information(self, "Atualização", "Você já está na versão mais nova.")
                return
            versao, notas = achou
            if self.pag_chat.trabalho and self.pag_chat.trabalho.isRunning():
                # não interrompe uma resposta: tenta de novo em 1 minuto
                self.texto_update(f"⬇  v{versao} disponível")
                self.botao_update.setEnabled(True)
                return QTimer.singleShot(60000, self.procurar_atualizacao)
            self.texto_update(f"⬇  Instalando v{versao}…")
            rodar(self, atualizador.aplicar,
                  ok=lambda _: self.reiniciar(versao, notas), erro=falhou)

        def falhou(msg):
            self.botao_update.setEnabled(True)
            self.texto_update(f"🔄  Atualizar (v{atualizador.versao_local()})")
            if manual:
                QMessageBox.warning(self, "Atualização", f"Não deu para atualizar agora:\n{msg}")
        rodar(self, atualizador.verificar, ok=resultado, erro=falhou)

    def reiniciar(self, versao, notas):
        """Abre o app de novo (já com os arquivos novos) e fecha este."""
        self.cfg["novidades"] = [versao, notas]
        nucleo.salvar_config(self.cfg)
        subprocess.Popen([sys.executable, str(Path(__file__).resolve())], cwd=str(Path(__file__).resolve().parent))
        QApplication.quit()

    @staticmethod
    def checar_claude():
        exe = nucleo.achar_claude()
        if not exe:
            return "⚠ Comando 'claude' não encontrado.\nInstale o Claude Code e reabra."
        return f"✔ {nucleo.versao_claude(exe)}\n{exe}"

    # ---------- tamanho na tela ----------
    def texto_update(self, texto):
        self._texto_update = texto
        self.botao_update.setToolTip(texto)
        self.botao_update.setText(texto.split()[0] if self.compacta else texto)

    def mudar_zoom(self, passo):
        """+1 aumenta a letra, -1 diminui, 0 volta ao normal (10)."""
        self.zoom = 10 if passo == 0 else max(ZOOM_MIN, min(ZOOM_MAX, self.zoom + passo))
        QApplication.instance().setStyleSheet(estilo(self.zoom))
        self.cfg["zoom"] = self.zoom
        nucleo.salvar_config(self.cfg)
        self.statusBar().showMessage(f"Zoom: {round(self.zoom * 10)}%  (Ctrl+0 volta ao normal)", 2500)

    def resizeEvent(self, ev):
        """Janela estreita: a barra lateral vira só ícones para sobrar espaço."""
        if not hasattr(self, "pag_chat"):      # ainda montando a janela
            return super().resizeEvent(ev)
        compacta = self.width() < 860
        if compacta != self.compacta:
            self.compacta = compacta
            self.barra.setFixedWidth(64 if compacta else 210)
            self.logo_texto.setVisible(not compacta)
            self.menu.setObjectName("menuc" if compacta else "menu")   # menos espaço interno
            self.menu.style().unpolish(self.menu)
            self.menu.style().polish(self.menu)
            for i, nome in enumerate(self.nomes_menu):
                item = self.menu.item(i)
                item.setText(nome.split()[0] if compacta else nome)
                item.setTextAlignment(Qt.AlignCenter if compacta else Qt.AlignLeft | Qt.AlignVCenter)
                item.setToolTip(nome.split(maxsplit=1)[1])
            self.info.setVisible(not compacta)
            self.ollama_info.setVisible(not compacta)
            self.texto_update(self._texto_update)
        self.pag_chat.dica_forca.setVisible(self.width() > 1000)
        estreita = self.width() < 900
        if estreita != getattr(self, "estreita", None):
            self.estreita = estreita
            self.pag_chat.mostrar_ajustes(not estreita)   # estreita: recolhe; larga: abre
        super().resizeEvent(ev)

    def trocar_pagina(self, i):
        self.paginas.setCurrentIndex(i)
        if i == 1:
            self.pag_skills.atualizar()

    def closeEvent(self, ev):
        self.cfg["janela"] = self.saveGeometry().toBase64().data().decode("ascii")
        nucleo.salvar_config(self.cfg)
        if self.cfg.get("manter_carregado", True) and getattr(self, "modelo_aquecido", None):
            nucleo.ollama_liberar(self.cfg["ollama_url"], self.modelo_aquecido)  # devolve a GPU
        t = self.pag_chat.trabalho
        if t and t.isRunning():
            t.parar()
            t.wait(6000)
        if self.pag_instalar.varredura:
            self.pag_instalar.varredura.limpar()
        super().closeEvent(ev)


# ============================================================
# 10. INÍCIO
# ============================================================
class SemRodinha(QObject):
    """
    Impede que girar a rodinha do mouse por cima de uma caixa de seleção
    troque a opção sem querer (ex.: Conexão mudando para "Conta Anthropic").
    A rodinha só funciona depois de clicar na caixa.
    """
    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Wheel and isinstance(obj, QComboBox) and not obj.hasFocus():
            ev.ignore()
            return True
        return False


def main():
    icone.identidade_windows()          # precisa vir antes de criar a janela
    app = QApplication(sys.argv)
    ico, png = icone.caminhos()
    app.setWindowIcon(QIcon(str(ico if os.name == "nt" else png)))
    app.setApplicationName("Painel Claude Code")
    app.setStyleSheet(estilo(int(nucleo.carregar_config().get("zoom", 10))))
    filtro = SemRodinha(app)
    app.installEventFilter(filtro)
    janela = JanelaPrincipal()
    janela.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
