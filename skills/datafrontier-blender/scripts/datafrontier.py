# -*- coding: utf-8 -*-
"""
datafrontier.py — peças do jogo "Data Frontier: Kepra-7" no Blender, prontas para a Unity.

Estilo: industrial estilizado, low poly (parecido com o Satisfactory).

REGRAS DE TODA PEÇA (o script garante e confere):
  - 1 unidade = 1 m; a base ocupa quadrados INTEIROS do grid (1x1, 2x1, 2x2...)
  - origem (pivô) no CENTRO DA BASE (x=0, y=0, z=0 = chão)
  - escala aplicada (1, 1, 1) e rotação zerada
  - materiais: "Estrutura" (cinza metálico), "Stratyon" (azul ciano, detalhes),
               "Seguranca" (listras amarelo e preto, áreas de risco)
  - entradas/saídas de esteira no MEIO dos lados, com a superfície da esteira a 0,08 m
  - low poly: até 500 triângulos por peça (padrão)
  - +Y = lado da SAÍDA da peça (frente); -Y = entrada

Uso (dentro do Blender, pelo MCP):
    import importlib.util, os
    p = os.path.expanduser("~/.claude/skills/datafrontier-blender/scripts/datafrontier.py")
    spec = importlib.util.spec_from_file_location("datafrontier", p)
    df = importlib.util.module_from_spec(spec); spec.loader.exec_module(df)
    print(df.bau())                                   # cria o baú
    print(df.conferir("Bau_Armazenamento"))           # confere as regras
    print(df.exportar_fbx("Bau_Armazenamento", r"C:\\...\\Assets\\Modelos"))
"""
import math
import os
import bpy
import bmesh
from mathutils import Vector, Matrix

VERSAO = "1.0"
LIMITE_TRI = 500
ALTURA_ESTEIRA = 0.08
COLECAO = "DataFrontier_Pecas"

# ============================================================
# 1. MATERIAIS (os 3 do jogo)
# ============================================================
CORES = {
    "Estrutura": (0.32, 0.34, 0.37, 1.0),
    "Stratyon": (0.00, 0.78, 0.95, 1.0),
    "Seguranca": (0.98, 0.76, 0.05, 1.0),
}


def _textura_listras(pasta=None):
    """Cria (uma vez) a imagem de listras diagonais amarelo/preto usada no material Seguranca."""
    nome = "seguranca_listras.png"
    img = bpy.data.images.get(nome)
    if img is None:
        tam = 64
        img = bpy.data.images.new(nome, tam, tam, alpha=False)
        px = []
        for y in range(tam):
            for x in range(tam):
                faixa = ((x + y) // (tam // 4)) % 2      # 4 faixas diagonais por imagem
                c = CORES["Seguranca"] if faixa == 0 else (0.03, 0.03, 0.03, 1.0)
                px.extend(c)
        img.pixels = px
    if pasta:
        caminho = os.path.join(pasta, nome)
        img.filepath_raw = caminho
        img.file_format = "PNG"
        img.save()
    return img


def materiais():
    """Cria/atualiza os 3 materiais. A cor também vai em diffuse_color (a Unity lê)."""
    M = {}
    for nome, cor in CORES.items():
        m = bpy.data.materials.get(nome) or bpy.data.materials.new(nome)
        m.use_nodes = True
        m.diffuse_color = cor
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        b = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(b.outputs[0], out.inputs[0])
        b.inputs["Base Color"].default_value = cor
        if nome == "Estrutura":
            b.inputs["Metallic"].default_value = 0.8
            b.inputs["Roughness"].default_value = 0.45
        elif nome == "Stratyon":
            b.inputs["Metallic"].default_value = 0.2
            b.inputs["Roughness"].default_value = 0.3
            b.inputs["Emission Color"].default_value = cor
            b.inputs["Emission Strength"].default_value = 1.5
        else:  # Seguranca: listras pela textura
            b.inputs["Metallic"].default_value = 0.1
            b.inputs["Roughness"].default_value = 0.6
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = _textura_listras()
            tex.interpolation = "Closest"
            nt.links.new(tex.outputs["Color"], b.inputs["Base Color"])
        M[nome] = m
    return M


# ============================================================
# 2. MONTAGEM LOW POLY (tudo vira UMA malha por peça)
# ============================================================
class Montagem:
    """Junta caixas num bmesh só, com índice de material e UV (para as listras)."""
    ORDEM = ("Estrutura", "Stratyon", "Seguranca")

    def __init__(self):
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new("UVMap")

    def caixa(self, tam, centro, mat="Estrutura", chanfro=0.0):
        """Caixa (x, y, z) em metros. chanfro>0 corta as arestas de cima (visual industrial, poucos polígonos)."""
        bm = self.bm
        antes = set(bm.faces)
        geo = bmesh.ops.create_cube(bm, size=1.0)
        vs = geo["verts"]
        for v in vs:
            v.co = Vector((v.co.x * tam[0] + centro[0], v.co.y * tam[1] + centro[1], v.co.z * tam[2] + centro[2]))
        if chanfro > 0:
            topo = max(v.co.z for v in vs)
            arestas = [e for e in bm.edges if all(v in vs for v in e.verts)
                       and all(abs(v.co.z - topo) < 1e-6 for v in e.verts)]
            bmesh.ops.bevel(bm, geom=arestas, offset=chanfro, segments=1, affect="EDGES", profile=0.5)
        novas = [f for f in bm.faces if f not in antes]
        idx = self.ORDEM.index(mat)
        for f in novas:
            f.material_index = idx
            n = f.normal
            for l in f.loops:
                p = l.vert.co
                # projeção pelo eixo dominante: 1 m = 4 repetições da textura
                if abs(n.z) >= max(abs(n.x), abs(n.y)):
                    u, w = p.x, p.y
                elif abs(n.x) >= abs(n.y):
                    u, w = p.y, p.z
                else:
                    u, w = p.x, p.z
                l[self.uv].uv = (u * 4, w * 4)
        return novas

    def finalizar(self, nome, col, M):
        bmesh.ops.remove_doubles(self.bm, verts=self.bm.verts, dist=1e-5)
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        me = bpy.data.meshes.new(nome)
        self.bm.to_mesh(me)
        self.bm.free()
        for f in me.polygons:
            f.use_smooth = False                     # low poly: faces retas
        for k in self.ORDEM:
            me.materials.append(M[k])
        o = bpy.data.objects.new(nome, me)
        col.objects.link(o)
        return o


def _colecao():
    cena = bpy.context.scene
    col = bpy.data.collections.get(COLECAO) or bpy.data.collections.new(COLECAO)
    if col.name not in cena.collection.children:
        cena.collection.children.link(col)
    return col


def _substituir(nome):
    o = bpy.data.objects.get(nome)
    if o is not None:
        me = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        if me and me.users == 0:
            bpy.data.meshes.remove(me)


def porta_esteira(m, lado, tipo, meia_larg):
    """
    Entrada/saída de esteira no MEIO do lado, superfície a 0,08 m.
    lado: "+Y", "-Y", "+X", "-X". tipo: "saida" (seta Stratyon) ou "entrada".
    Fica dentro do quadrado do grid (sai do corpo até a borda).
    """
    eixo = 1 if lado[1] == "Y" else 0
    s = 1 if lado[0] == "+" else -1
    larg, alt, prof = 0.46, 0.24, 0.06               # moldura
    borda = 0.5 * 1.0                                 # metade do quadrado (peças 1x1; usar meia_larg em maiores)
    borda = meia_larg
    c_out = borda - prof / 2                          # encostada na borda do grid

    def pos(ao_longo, fora, z):
        return (fora, ao_longo, z) if eixo == 0 else (ao_longo, fora, z)

    def tam(a, f, z):
        return (f, a, z) if eixo == 0 else (a, f, z)

    # moldura de segurança (dois pilares + travessa) e o "piso" da esteira em 0,08 m
    m.caixa(tam(0.05, prof, alt), pos(-larg / 2 + 0.025, s * c_out, alt / 2), "Seguranca")
    m.caixa(tam(0.05, prof, alt), pos(larg / 2 - 0.025, s * c_out, alt / 2), "Seguranca")
    m.caixa(tam(larg, prof, 0.05), pos(0, s * c_out, alt - 0.025), "Seguranca")
    m.caixa(tam(larg - 0.10, prof + 0.02, ALTURA_ESTEIRA), pos(0, s * (c_out - 0.01), ALTURA_ESTEIRA / 2), "Estrutura")
    # boca escura recuada
    m.caixa(tam(larg - 0.10, 0.02, alt - 0.13), pos(0, s * (borda - prof - 0.005), ALTURA_ESTEIRA + (alt - 0.13) / 2), "Estrutura")
    if tipo == "saida":   # seta ciano em cima indicando a saída
        m.caixa(tam(0.14, 0.03, 0.03), pos(0, s * (c_out + 0.005), alt + 0.02), "Stratyon")


# ============================================================
# 3. PEÇAS
# ============================================================
def bau(nome="Bau_Armazenamento", entradas=("-Y",), saidas=("+Y",)):
    """
    Baú de armazenamento 1 x 1 x 1 m (ocupa 1 quadrado do grid).
    Entrada atrás (-Y) e saída na frente (+Y) por padrão.
    """
    M = materiais()
    col = _colecao()
    _substituir(nome)
    m = Montagem()
    H = 1.0
    # base (sapata) e corpo
    m.caixa((1.0, 1.0, 0.06), (0, 0, 0.03), "Estrutura")
    m.caixa((0.86, 0.86, 0.80), (0, 0, 0.06 + 0.40), "Estrutura")
    # tampa com chanfro + painel Stratyon no topo
    m.caixa((0.96, 0.96, 0.11), (0, 0, 0.86 + 0.055), "Estrutura", chanfro=0.03)   # tampa até 0,97
    m.caixa((0.50, 0.50, 0.03), (0, 0, 0.97 + 0.015), "Stratyon")                   # painel até 1,00 m
    m.caixa((0.16, 0.06, 0.025), (0, 0.30, 0.97 + 0.0125), "Estrutura")      # pegador da tampa
    # 4 colunas de canto (reforço)
    for sx in (-1, 1):
        for sy in (-1, 1):
            m.caixa((0.08, 0.08, 0.92), (sx * 0.45, sy * 0.45, 0.46), "Estrutura")
    # faixas de reforço horizontais nos 4 lados (relevo industrial)
    for s in (-1, 1):
        m.caixa((0.82, 0.03, 0.06), (0, s * 0.44, 0.62), "Estrutura")
        m.caixa((0.03, 0.82, 0.06), (s * 0.44, 0, 0.62), "Estrutura")
    # luzes Stratyon verticais nas laterais (identidade da empresa)
    for s in (-1, 1):
        m.caixa((0.02, 0.10, 0.30), (s * 0.435, 0, 0.40), "Stratyon")
    # faixa de segurança na base da frente e de trás (área de esteira)
    for s in (-1, 1):
        m.caixa((0.86, 0.02, 0.04), (0, s * 0.435, 0.30), "Seguranca")
    # entradas e saídas de esteira
    for lado in entradas:
        porta_esteira(m, lado, "entrada", 0.5)
    for lado in saidas:
        porta_esteira(m, lado, "saida", 0.5)
    o = m.finalizar(nome, col, M)
    return conferir(o.name)


# ============================================================
# 4. CONFERIR AS REGRAS (só lê — não muda nada)
# ============================================================
def conferir(nome, limite_tri=LIMITE_TRI):
    """Tabela com cada regra: OK ou ERRO + dica."""
    o = bpy.data.objects.get(nome)
    if o is None:
        return f"Objeto '{nome}' não existe."
    bpy.context.view_layer.update()
    me = o.data
    pts = [o.matrix_world @ v.co for v in me.vertices]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    d = mx - mn
    tri = sum(len(f.vertices) - 2 for f in me.polygons)
    mats = [m.name for m in me.materials if m]
    usados = sorted({me.materials[f.material_index].name for f in me.polygons if me.materials})

    def inteiro(v):
        return abs(v - round(v)) < 0.011 and round(v) >= 1

    linhas = [f"| Regra | Valor | OK? |", "|---|---|---|"]

    def reg(regra, valor, ok, dica=""):
        linhas.append(f"| {regra} | {valor} | {'✅' if ok else '❌ ' + dica} |")

    reg("Base em quadrados inteiros", f"{d.x:.3f} x {d.y:.3f} m", inteiro(d.x) and inteiro(d.y),
        "a pegada (X e Y) deve dar 1, 2, 3... m")
    reg("Origem no centro da base", f"({o.location.x:.3f}, {o.location.y:.3f}, {o.location.z:.3f})",
        o.location.length < 0.001 and abs(mn.z) < 0.001 and abs((mn.x + mx.x) / 2) < 0.011 and abs((mn.y + mx.y) / 2) < 0.011,
        "origem em (0,0,0) com o fundo em z=0")
    reg("Escala aplicada", tuple(round(v, 3) for v in o.scale), all(abs(v - 1) < 1e-4 for v in o.scale),
        "Ctrl+A → Scale")
    reg("Rotação zerada", tuple(round(math.degrees(v), 1) for v in o.rotation_euler),
        all(abs(v) < 1e-4 for v in o.rotation_euler), "Ctrl+A → Rotation")
    reg("Materiais do jogo", ", ".join(usados) or "nenhum",
        set(usados) <= set(CORES) and "Estrutura" in usados, "use só Estrutura / Stratyon / Seguranca")
    reg("Low poly", f"{tri} triângulos (limite {limite_tri})", tri <= limite_tri, "simplifique")
    reg("Altura", f"{d.z:.3f} m", abs(d.z - round(d.z, 1)) < 0.006 and d.z > 0.05, "use alturas redondas (ex.: 1,00 m)")
    return f"{o.name} (datafrontier v{VERSAO})\n" + "\n".join(linhas)


# ============================================================
# 5. EXPORTAR PARA A UNITY
# ============================================================
def exportar_fbx(nome, pasta):
    """
    Exporta UMA peça em FBX para a Unity (1 unidade = 1 m, sem rotação extra) e salva a
    textura das listras ao lado. Exporte direto em Assets/Modelos do projeto.
    """
    o = bpy.data.objects.get(nome)
    if o is None:
        return f"Objeto '{nome}' não existe."
    os.makedirs(pasta, exist_ok=True)
    _textura_listras(pasta)                  # seguranca_listras.png ao lado do FBX
    caminho = os.path.join(pasta, f"{nome}.fbx")
    if bpy.context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    for x in bpy.context.view_layer.objects:
        x.select_set(False)
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.export_scene.fbx(
        filepath=caminho, use_selection=True, object_types={"MESH"},
        apply_unit_scale=True, apply_scale_options="FBX_SCALE_UNITS", bake_space_transform=True,
        axis_forward="-Z", axis_up="Y", mesh_smooth_type="FACE", path_mode="STRIP", embed_textures=False)
    return f"FBX salvo: {caminho} (+ seguranca_listras.png na mesma pasta)"


def salvar():
    if bpy.data.filepath:
        bpy.ops.wm.save_mainfile()
        return f"Salvo: {bpy.data.filepath}"
    return "ATENÇÃO: arquivo sem nome — peça ao usuário para salvar o .blend (File > Save As)."
