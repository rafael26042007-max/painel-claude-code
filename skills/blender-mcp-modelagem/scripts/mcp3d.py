"""
mcp3d.py — biblioteca de modelagem para usar no Blender pelo MCP (execute_blender_code).

COMO CARREGAR (uma vez por sessão do Blender):
    import sys, importlib.util, os
    p = os.path.expanduser("~/.claude/skills/blender-mcp-modelagem/scripts/mcp3d.py")
    spec = importlib.util.spec_from_file_location("mcp3d", p)
    mod = importlib.util.module_from_spec(spec); sys.modules["mcp3d"] = mod; spec.loader.exec_module(mod)
    print(mod.ajuda())

DEPOIS, em cada chamada:
    import mcp3d as m

REGRAS DA BIBLIOTECA
  • Todas as MEDIDAS e POSIÇÕES são em MILÍMETROS. A biblioteca converte para metros.
  • Nada aqui depende de "objeto ativo/selecionado" (bpy.ops): funciona pelo MCP sem erro de contexto.
  • Cada função de criação devolve o objeto criado e o coloca na coleção pedida.
  • eixo = "X", "Y" ou "Z": direção do comprimento/altura da peça (ex.: pino deitado → eixo="X").
"""

# ============================================================
# 1. IMPORTS E CONVERSÃO DE UNIDADES
# ============================================================
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

VERSAO = "1.0"


def mm(valor):
    """milímetros → metros (unidade interna do Blender)."""
    return valor / 1000.0


def _vec_mm(xyz):
    return Vector((mm(xyz[0]), mm(xyz[1]), mm(xyz[2])))


# Rotação que leva o eixo Z (padrão das primitivas) para o eixo pedido
_GIRO_EIXO = {
    "Z": Matrix.Identity(4),
    "X": Matrix.Rotation(math.radians(90), 4, "Y"),
    "Y": Matrix.Rotation(math.radians(-90), 4, "X"),
}


_contador_fase = [0]


def _fase(segmentos):
    """Giro pequeno e diferente para cada cilindro/tubo novo (em radianos).
    Evita que peça e cortador tenham vértices alinhados — isso estraga o boolean
    (sobram arestas abertas). O tamanho final quase não muda (< 0,15% em 64 lados)."""
    _contador_fase[0] += 1
    passo = 2 * math.pi / segmentos
    return (_contador_fase[0] * 0.381966) % 1.0 * passo


def _girar_para_eixo(bm, eixo):
    eixo = eixo.upper()
    if eixo not in _GIRO_EIXO:
        raise ValueError('eixo deve ser "X", "Y" ou "Z"')
    if eixo != "Z":
        bmesh.ops.transform(bm, matrix=_GIRO_EIXO[eixo], verts=bm.verts)


# ============================================================
# 2. COLEÇÕES, OBJETOS E SEGURANÇA
# ============================================================
def colecao(nome):
    """Pega (ou cria) uma coleção dentro da cena atual."""
    cena = bpy.context.scene
    col = bpy.data.collections.get(nome)
    if col is None:
        col = bpy.data.collections.new(nome)
    if col.name not in [c.name for c in cena.collection.children_recursive]:
        cena.collection.children.link(col)
    return col


def _objeto_de_bmesh(nome, bm, col, centro_mm=(0, 0, 0)):
    """Transforma um bmesh em objeto. Se já existir um objeto com esse nome NA MESMA coleção,
    ele é substituído (permite refazer uma peça). Em outra coleção, nunca é tocado."""
    if isinstance(col, str):
        col = colecao(col)
    antigo = bpy.data.objects.get(nome)
    if antigo is not None and col in antigo.users_collection:
        apagar(antigo)
    malha = bpy.data.meshes.new(nome)
    bm.to_mesh(malha)
    bm.free()
    malha.validate()
    obj = bpy.data.objects.new(nome, malha)
    col.objects.link(obj)
    obj.location = _vec_mm(centro_mm)
    return obj


def obj(nome):
    """Objeto pelo nome (erro claro se não existir)."""
    o = bpy.data.objects.get(nome)
    if o is None:
        raise KeyError(f"Objeto '{nome}' não existe. Objetos: {[x.name for x in bpy.data.objects]}")
    return o


def apagar(alvo):
    """Apaga UM objeto (e a malha dele, se ninguém mais usa). Use só em peças que VOCÊ criou."""
    o = obj(alvo) if isinstance(alvo, str) else alvo
    malha = o.data if o.type == "MESH" else None
    bpy.data.objects.remove(o, do_unlink=True)
    if malha is not None and malha.users == 0:
        bpy.data.meshes.remove(malha)


def esconder(*nomes):
    """Esconde na viewport e no render, SEM apagar. Aceita nomes ou objetos."""
    feitos = []
    for n in nomes:
        o = obj(n) if isinstance(n, str) else n
        o.hide_set(True)
        o.hide_render = True
        feitos.append(o.name)
    return feitos


def mostrar(*nomes):
    for n in nomes:
        o = obj(n) if isinstance(n, str) else n
        o.hide_set(False)
        o.hide_render = False


# ============================================================
# 3. PRIMITIVAS (tudo em mm)
# ============================================================
def cilindro(nome, diametro, altura, centro=(0, 0, 0), eixo="Z", segmentos=64, col="Coleção"):
    """Cilindro maciço centrado em 'centro'. 'altura' corre ao longo do 'eixo'."""
    bm = bmesh.new()
    r = mm(diametro) / 2
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segmentos,
                          radius1=r, radius2=r, depth=mm(altura))
    bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(_fase(segmentos), 3, "Z"), verts=bm.verts)
    _girar_para_eixo(bm, eixo)
    return _objeto_de_bmesh(nome, bm, col, centro)


def tubo(nome, d_externo, d_interno, altura, centro=(0, 0, 0), eixo="Z", segmentos=64, col="Coleção"):
    """Tubo/anel/olhal (cilindro oco) feito direto na malha — sem boolean, sempre limpo."""
    if d_interno >= d_externo:
        raise ValueError("d_interno precisa ser menor que d_externo")
    bm = bmesh.new()
    re, ri, h = mm(d_externo) / 2, mm(d_interno) / 2, mm(altura) / 2
    oe_b, oe_t, oi_b, oi_t = [], [], [], []
    fase = _fase(segmentos)
    for i in range(segmentos):
        a = 2 * math.pi * i / segmentos + fase
        c, s = math.cos(a), math.sin(a)
        oe_b.append(bm.verts.new((re * c, re * s, -h)))
        oe_t.append(bm.verts.new((re * c, re * s, h)))
        oi_b.append(bm.verts.new((ri * c, ri * s, -h)))
        oi_t.append(bm.verts.new((ri * c, ri * s, h)))
    for i in range(segmentos):
        j = (i + 1) % segmentos
        bm.faces.new((oe_b[i], oe_b[j], oe_t[j], oe_t[i]))      # parede de fora
        bm.faces.new((oi_b[j], oi_b[i], oi_t[i], oi_t[j]))      # parede de dentro
        bm.faces.new((oe_t[i], oe_t[j], oi_t[j], oi_t[i]))      # tampa de cima
        bm.faces.new((oe_b[j], oe_b[i], oi_b[i], oi_b[j]))      # tampa de baixo
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    _girar_para_eixo(bm, eixo)
    return _objeto_de_bmesh(nome, bm, col, centro)


def caixa(nome, x, y, z, centro=(0, 0, 0), col="Coleção"):
    """Caixa com tamanho x × y × z (mm), centrada em 'centro'."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(mm(x), mm(y), mm(z)), verts=bm.verts)
    return _objeto_de_bmesh(nome, bm, col, centro)


def esfera(nome, diametro, centro=(0, 0, 0), segmentos=48, aneis=24, col="Coleção"):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segmentos, v_segments=aneis, radius=mm(diametro) / 2)
    return _objeto_de_bmesh(nome, bm, col, centro)


def torus(nome, d_central, d_tubo, centro=(0, 0, 0), eixo="Z", segmentos=64, segmentos_tubo=16, col="Coleção"):
    """Toro (rosquinha). d_central = diâmetro da linha do meio do tubo; d_tubo = grossura."""
    bm = bmesh.new()
    R, r = mm(d_central) / 2, mm(d_tubo) / 2
    grade = []
    for i in range(segmentos):
        a = 2 * math.pi * i / segmentos
        linha = []
        for k in range(segmentos_tubo):
            b = 2 * math.pi * k / segmentos_tubo
            linha.append(bm.verts.new(((R + r * math.cos(b)) * math.cos(a),
                                       (R + r * math.cos(b)) * math.sin(a),
                                       r * math.sin(b))))
        grade.append(linha)
    for i in range(segmentos):
        for k in range(segmentos_tubo):
            i2, k2 = (i + 1) % segmentos, (k + 1) % segmentos_tubo
            bm.faces.new((grade[i][k], grade[i2][k], grade[i2][k2], grade[i][k2]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    _girar_para_eixo(bm, eixo)
    return _objeto_de_bmesh(nome, bm, col, centro)


def prisma_hexagonal(nome, entre_faces, altura, centro=(0, 0, 0), eixo="Z", col="Coleção"):
    """Sextavado (cabeça de parafuso, porca). 'entre_faces' = medida da chave (ex.: 17 mm)."""
    bm = bmesh.new()
    r = mm(entre_faces) / 2 / math.cos(math.radians(30))
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=6,
                          radius1=r, radius2=r, depth=mm(altura))
    bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(30), 3, "Z"), verts=bm.verts)
    _girar_para_eixo(bm, eixo)
    return _objeto_de_bmesh(nome, bm, col, centro)


def perfil_extrudado(nome, pontos, espessura, centro=(0, 0, 0), plano="XZ", col="Coleção"):
    """
    Desenha um contorno 2D (lista de pontos em mm, em ordem, sem repetir o 1º no fim)
    e dá espessura a ele (centralizada no plano).
      plano="XY": pontos (x, y), espessura em Z     plano="XZ": pontos (x, z), espessura em Y
      plano="YZ": pontos (y, z), espessura em X
    Bom para: corpo de biela, suporte, engrenagem, chapa recortada, letras simples.
    """
    plano = plano.upper()
    def p3(a, b, c):
        return {"XY": (mm(a), mm(b), c), "XZ": (mm(a), c, mm(b)), "YZ": (c, mm(a), mm(b))}[plano]
    normal = {"XY": Vector((0, 0, 1)), "XZ": Vector((0, 1, 0)), "YZ": Vector((1, 0, 0))}[plano]
    e = mm(espessura)
    bm = bmesh.new()
    base = [bm.verts.new(p3(a, b, -e / 2)) for a, b in pontos]
    face = bm.faces.new(base)
    ext = bmesh.ops.extrude_face_region(bm, geom=[face])
    novos = [g for g in ext["geom"] if isinstance(g, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, vec=normal * e, verts=novos)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _objeto_de_bmesh(nome, bm, col, centro)


def engrenagem(nome, dentes, modulo, espessura, furo=0, centro=(0, 0, 0), eixo="Z", col="Coleção"):
    """
    Engrenagem reta simplificada (dentes trapezoidais).
      diâmetro primitivo = modulo × dentes   |   externo = primitivo + 2×modulo
    Ex.: engrenagem("Eng_20", 20, 2, 8, furo=8) → Ø primitivo 40 mm, externo 44 mm.
    """
    rp = modulo * dentes / 2
    re, rr = rp + modulo, rp - 1.25 * modulo
    passo = 2 * math.pi / dentes
    pontos = []
    for i in range(dentes):
        a0 = i * passo
        for frac, r in ((0.00, rr), (0.15, rr), (0.32, re), (0.50, re), (0.67, rr), (0.85, rr)):
            ang = a0 + frac * passo
            pontos.append((r * math.cos(ang), r * math.sin(ang)))
    # tira pontos repetidos colados (fim de um dente = começo do outro)
    limpos = []
    for p_ in pontos:
        if not limpos or (abs(p_[0] - limpos[-1][0]) > 1e-6 or abs(p_[1] - limpos[-1][1]) > 1e-6):
            limpos.append(p_)
    o = perfil_extrudado(nome, limpos, espessura, centro=(0, 0, 0), plano="XY", col=col)
    if eixo.upper() != "Z":
        o.data.transform(_GIRO_EIXO[eixo.upper()])
    o.location = _vec_mm(centro)
    if furo:
        globals()["furo"](o, furo, espessura + 1, centro, eixo)
    return o


def posicoes_circulo(quantidade, diametro, centro=(0, 0, 0), plano="XY", angulo_inicial=0):
    """Pontos (mm) igualmente espaçados num círculo — para furos de flange, parafusos, dentes."""
    cx, cy, cz = centro
    r = diametro / 2
    pts = []
    for i in range(quantidade):
        a = math.radians(angulo_inicial) + 2 * math.pi * i / quantidade
        u, v = r * math.cos(a), r * math.sin(a)
        pts.append({"XY": (cx + u, cy + v, cz), "XZ": (cx + u, cy, cz + v), "YZ": (cx, cy + u, cz + v)}[plano.upper()])
    return pts


# ============================================================
# 4. OPERAÇÕES (boolean, furo, juntar) — sem bpy.ops
# ============================================================
def _aplicar_modificador(o, mod):
    """Aplica um modificador lendo a malha avaliada (não precisa de contexto/seleção)."""
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    nova = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    o.modifiers.remove(mod)
    antiga = o.data
    o.data = nova
    nova.name = antiga.name
    if antiga.users == 0:
        bpy.data.meshes.remove(antiga)


def boolean(alvo, cortador, operacao="DIFFERENCE", apagar_cortador=True):
    """
    operacao: "DIFFERENCE" (tirar), "UNION" (somar) ou "INTERSECT".
    Aplica na hora. O cortador é apagado depois (apagar_cortador=False para manter).
    Dica: o cortador deve PASSAR um pouco das faces (0,1 mm a mais) para não sobrar película.
    """
    a = obj(alvo) if isinstance(alvo, str) else alvo
    c = obj(cortador) if isinstance(cortador, str) else cortador
    mod = a.modifiers.new("Bool_" + c.name, "BOOLEAN")
    mod.operation = operacao
    mod.solver = "EXACT"
    mod.object = c
    c.hide_set(True)
    _aplicar_modificador(a, mod)
    if apagar_cortador:
        apagar(c)
    return a


def furo(alvo, diametro, profundidade, centro, eixo="Z"):
    """Abre um furo cilíndrico (passante se a profundidade passar da peça)."""
    a = obj(alvo) if isinstance(alvo, str) else alvo
    col = a.users_collection[0]
    c = cilindro("_cortador_furo", diametro, profundidade, centro, eixo, col=col)
    return boolean(a, c, "DIFFERENCE")


def juntar(nome, objetos, col=None, apagar_originais=True):
    """Junta várias peças num objeto só (como Ctrl+J), mantendo os materiais de cada uma.
    A origem do resultado fica no ponto (0,0,0) do mundo; use origem_em() se quiser mudar."""
    objs = [obj(o) if isinstance(o, str) else o for o in objetos]
    if col is None:
        col = objs[0].users_collection[0]
    dg = bpy.context.evaluated_depsgraph_get()
    bm = bmesh.new()
    materiais = []
    for o in objs:
        temp = bpy.data.meshes.new_from_object(o.evaluated_get(dg), depsgraph=dg)
        temp.transform(o.matrix_world)
        mapa = []
        for slot in o.material_slots:
            if slot.material not in materiais:
                materiais.append(slot.material)
            mapa.append(materiais.index(slot.material))
        antes = len(bm.faces)
        bm.from_mesh(temp)
        bm.faces.ensure_lookup_table()
        for f in list(bm.faces)[antes:]:
            f.material_index = mapa[f.material_index] if mapa else 0
        bpy.data.meshes.remove(temp)
    if apagar_originais:
        for o in objs:
            apagar(o)
    novo = _objeto_de_bmesh(nome, bm, col, (0, 0, 0))
    for m_ in materiais:
        novo.data.materials.append(m_)
    return novo


# ============================================================
# 5. POSIÇÃO, ORIGEM E ROTAÇÃO
# ============================================================
def posicionar(alvo, x=None, y=None, z=None):
    """Coloca a ORIGEM do objeto na posição (mm). Eixos não informados ficam como estão."""
    o = obj(alvo) if isinstance(alvo, str) else alvo
    if x is not None: o.location.x = mm(x)
    if y is not None: o.location.y = mm(y)
    if z is not None: o.location.z = mm(z)
    return o


def mover(alvos, dx=0, dy=0, dz=0):
    """Desloca um ou vários objetos (mm)."""
    lista = alvos if isinstance(alvos, (list, tuple)) else [alvos]
    for a in lista:
        o = obj(a) if isinstance(a, str) else a
        o.location += _vec_mm((dx, dy, dz))


def girar(alvo, x=0, y=0, z=0):
    """Define a rotação em GRAUS."""
    o = obj(alvo) if isinstance(alvo, str) else alvo
    o.rotation_euler = (math.radians(x), math.radians(y), math.radians(z))
    return o


def origem_em(alvo, ponto_mm):
    """Muda a origem para 'ponto_mm' (coordenadas do mundo) SEM mexer na peça.
    Ex.: biela com origem no centro do olhal de cima, para girar em volta do pino."""
    o = obj(alvo) if isinstance(alvo, str) else alvo
    novo = _vec_mm(ponto_mm)
    local = o.matrix_world.inverted() @ novo
    o.data.transform(Matrix.Translation(-local))
    o.location = novo
    return o


# ============================================================
# 6. MATERIAIS E ACABAMENTO
# ============================================================
MATERIAIS_PRONTOS = {
    "aluminio":     ((0.91, 0.92, 0.92), 1.0, 0.35),
    "aco":          ((0.56, 0.57, 0.58), 1.0, 0.30),
    "aco_escuro":   ((0.20, 0.20, 0.22), 1.0, 0.25),
    "ferro_cinza":  ((0.38, 0.38, 0.38), 1.0, 0.55),
    "cobre":        ((0.95, 0.64, 0.54), 1.0, 0.25),
    "latao":        ((0.91, 0.78, 0.42), 1.0, 0.30),
    "borracha":     ((0.02, 0.02, 0.02), 0.0, 0.85),
    "plastico_preto": ((0.03, 0.03, 0.03), 0.0, 0.45),
    "plastico_branco": ((0.85, 0.85, 0.85), 0.0, 0.40),
    "madeira":      ((0.45, 0.28, 0.14), 0.0, 0.70),
    "vidro":        ((0.90, 0.95, 1.00), 0.0, 0.05),
}


def material(nome, cor=(0.8, 0.8, 0.8), metalico=0.0, rugosidade=0.5, pronto=None):
    """Pega (ou cria) um material Principled BSDF.
    pronto = uma chave de MATERIAIS_PRONTOS (ex.: "aluminio") para usar valores realistas."""
    if pronto:
        cor, metalico, rugosidade = MATERIAIS_PRONTOS[pronto]
    mat = bpy.data.materials.get(nome) or bpy.data.materials.new(nome)
    mat.use_nodes = True
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        bsdf = mat.node_tree.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*cor, 1.0)
    bsdf.inputs["Metallic"].default_value = metalico
    bsdf.inputs["Roughness"].default_value = rugosidade
    mat.diffuse_color = (*cor, 1.0)          # cor no modo Solid da viewport
    mat.metallic, mat.roughness = metalico, rugosidade
    return mat


def aplicar_material(alvos, mat):
    """Troca o material de um ou vários objetos (todas as faces)."""
    lista = alvos if isinstance(alvos, (list, tuple)) else [alvos]
    m_ = bpy.data.materials.get(mat) if isinstance(mat, str) else mat
    for a in lista:
        o = obj(a) if isinstance(a, str) else a
        o.data.materials.clear()
        o.data.materials.append(m_)


def bevel(alvo, largura=0.5, segmentos=3, angulo=30):
    """Chanfro/arredondado nas quinas (modificador, fica editável). largura em mm."""
    o = obj(alvo) if isinstance(alvo, str) else alvo
    mod = o.modifiers.get("Bevel") or o.modifiers.new("Bevel", "BEVEL")
    mod.width = mm(largura)
    mod.segments = segmentos
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(angulo)
    mod.harden_normals = False
    return mod


def suavizar(alvo, angulo=30):
    """Shade smooth + bordas vivas acima de 'angulo' (o "Auto Smooth" do Blender 4.1+)."""
    o = obj(alvo) if isinstance(alvo, str) else alvo
    o.data.shade_smooth()
    o.data.set_sharp_from_angle(angle=math.radians(angulo))


# ============================================================
# 7. CONFERÊNCIA — SEMPRE use antes de dizer que terminou
# ============================================================
def _caixa_mundo(o):
    """Menor e maior ponto da peça no mundo, medidos pelos VÉRTICES reais
    (com modificadores e rotação). Não usa bound_box: girada, ela fica maior que a peça."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = o.evaluated_get(dg)
    malha = ev.to_mesh()
    try:
        mw = o.matrix_world
        cantos = [mw @ v.co for v in malha.vertices]
    finally:
        ev.to_mesh_clear()
    if not cantos:
        cantos = [o.matrix_world.translation.copy()]
    mn = Vector((min(c.x for c in cantos), min(c.y for c in cantos), min(c.z for c in cantos)))
    mx = Vector((max(c.x for c in cantos), max(c.y for c in cantos), max(c.z for c in cantos)))
    return mn, mx


def medidas(alvo):
    """Tamanho REAL no mundo (mm), já com rotação e modificadores: dict com x, y, z, centro, min, max."""
    o = obj(alvo) if isinstance(alvo, str) else alvo
    mn, mx = _caixa_mundo(o)
    r = lambda v: round(v * 1000, 2)
    return {"x": r(mx.x - mn.x), "y": r(mx.y - mn.y), "z": r(mx.z - mn.z),
            "centro": (r((mn.x + mx.x) / 2), r((mn.y + mx.y) / 2), r((mn.z + mx.z) / 2)),
            "min": (r(mn.x), r(mn.y), r(mn.z)), "max": (r(mx.x), r(mx.y), r(mx.z))}


def relatorio(alvo=None):
    """Imprime uma linha por objeto: posição, tamanho real (mm), rotação, material, escondido.
    alvo = nome de coleção, lista de objetos/nomes, ou None (cena toda)."""
    if alvo is None:
        objs = list(bpy.context.scene.objects)
    elif isinstance(alvo, str) and alvo in bpy.data.collections:
        objs = list(bpy.data.collections[alvo].all_objects)
    else:
        lista = alvo if isinstance(alvo, (list, tuple)) else [alvo]
        objs = [obj(a) if isinstance(a, str) else a for a in lista]
    linhas = []
    for o in objs:
        if o.type != "MESH":
            linhas.append(f"{o.name:<14} {o.type:<6} origem(mm)={tuple(round(v*1000,1) for v in o.location)}")
            continue
        md = medidas(o)
        rot = tuple(round(math.degrees(v), 1) for v in o.rotation_euler)
        mats = ",".join(s.material.name for s in o.material_slots if s.material) or "-"
        esc = "ESCONDIDO" if o.hide_get() else ""
        linhas.append(f"{o.name:<14} tam(mm)={md['x']}x{md['y']}x{md['z']} centro(mm)={md['centro']} "
                      f"rot={rot} mat={mats} {esc}")
    texto = "\n".join(linhas)
    print(texto)
    return texto


def conferir(alvo, x=None, y=None, z=None, tolerancia=0.5):
    """Compara o tamanho real (mm) com o esperado. Imprime OK ou DIFERENTE por eixo.
    Ex.: conferir("Biela", x=22)  → confere só a espessura.
    Retorna True só se TUDO bateu. Se der DIFERENTE, corrija ou avise o usuário — nunca esconda."""
    md = medidas(alvo)
    nome = alvo if isinstance(alvo, str) else alvo.name
    ok = True
    partes = []
    for eixo, esperado in (("x", x), ("y", y), ("z", z)):
        if esperado is None:
            continue
        real = md[eixo]
        bate = abs(real - esperado) <= tolerancia
        ok &= bate
        partes.append(f"{eixo}: esperado {esperado} / real {real} → {'OK' if bate else 'DIFERENTE'}")
    print(f"[conferir] {nome}: " + " | ".join(partes))
    return ok


def distancia(ponto_a, ponto_b):
    """Distância entre dois pontos em mm."""
    return round((Vector(ponto_a) - Vector(ponto_b)).length, 2)


# ============================================================
# 8. ARQUIVO, CÂMERA E FOTO
# ============================================================
def arquivo_aberto():
    """Caminho do .blend aberto ('' se nunca foi salvo)."""
    return bpy.data.filepath


def ja_esta_aberto(caminho):
    """True se 'caminho' já é o arquivo aberto. Se for, NÃO reabra (perderia o que não foi salvo)."""
    import os
    a = os.path.normcase(os.path.abspath(bpy.data.filepath or ""))
    b = os.path.normcase(os.path.abspath(caminho))
    return bool(bpy.data.filepath) and a == b


def salvar():
    """Salva o arquivo aberto (como Ctrl+S)."""
    if not bpy.data.filepath:
        raise RuntimeError("O arquivo nunca foi salvo: peça ao usuário um caminho (save_as).")
    bpy.ops.wm.save_mainfile(filepath=bpy.data.filepath)
    return bpy.data.filepath


def enquadrar_camera(alvos, distancia_fator=2.4, lente=50, altura_fator=0.7):
    """Põe a câmera da cena em vista de três quartos, mirando o centro dos alvos (sem criar objetos extras)."""
    lista = alvos if isinstance(alvos, (list, tuple)) else [alvos]
    if isinstance(alvos, str) and alvos in bpy.data.collections:
        lista = [o for o in bpy.data.collections[alvos].all_objects if o.type == "MESH"]
    objs = [obj(a) if isinstance(a, str) else a for a in lista]
    mins, maxs = zip(*[_caixa_mundo(o) for o in objs])
    mn = Vector((min(v.x for v in mins), min(v.y for v in mins), min(v.z for v in mins)))
    mx = Vector((max(v.x for v in maxs), max(v.y for v in maxs), max(v.z for v in maxs)))
    centro, tamanho = (mn + mx) / 2, (mx - mn).length
    cena = bpy.context.scene
    cam = cena.camera
    if cam is None:
        cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
        cena.collection.objects.link(cam)
        cena.camera = cam
    cam.data.lens = lente
    cam.data.clip_start = max(0.001, tamanho / 200)
    direcao = Vector((1.0, -1.0, altura_fator)).normalized()
    cam.location = centro + direcao * tamanho * distancia_fator
    cam.rotation_euler = (centro - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.constraints.clear()
    return cam


def motor_render(nome="EEVEE"):
    """Troca o motor de render com o nome certo para esta versão (no 5.x é BLENDER_EEVEE)."""
    opcoes = {e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items}
    alvo = {"EEVEE": "BLENDER_EEVEE", "CYCLES": "CYCLES", "WORKBENCH": "BLENDER_WORKBENCH"}[nome.upper()]
    if alvo == "BLENDER_EEVEE" and alvo not in opcoes and "BLENDER_EEVEE_NEXT" in opcoes:
        alvo = "BLENDER_EEVEE_NEXT"
    bpy.context.scene.render.engine = alvo
    return alvo


# ============================================================
# 9. AJUDA
# ============================================================
def ajuda():
    return f"""mcp3d {VERSAO} carregado. Medidas e posições em MILÍMETROS.
CRIAR   cilindro(nome, diametro, altura, centro, eixo) · tubo(nome, d_ext, d_int, altura, centro, eixo)
        caixa(nome, x, y, z, centro) · esfera(nome, d, centro) · torus(nome, d_central, d_tubo, centro, eixo)
        prisma_hexagonal(nome, entre_faces, altura, centro, eixo) · perfil_extrudado(nome, pontos, espessura, centro, plano)
        engrenagem(nome, dentes, modulo, espessura, furo, centro, eixo)
        posicoes_circulo(qtd, diametro, centro, plano)            (todas aceitam col="NomeDaColeção")
OPERAR  boolean(alvo, cortador, "DIFFERENCE"|"UNION"|"INTERSECT") · furo(alvo, d, prof, centro, eixo)
        juntar(nome, [objs]) · apagar(obj) · esconder(*nomes) · mostrar(*nomes) · colecao(nome)
POSIÇÃO posicionar(o, x, y, z) · mover(objs, dx, dy, dz) · girar(o, x, y, z graus) · origem_em(o, ponto)
ACABAR  material(nome, pronto="aluminio"|"aco_escuro"|...) · aplicar_material(objs, mat) · bevel(o, largura) · suavizar(o)
CONFERIR medidas(o) · relatorio(colecao_ou_lista) · conferir(o, x=, y=, z=) · distancia(a, b)
ARQUIVO arquivo_aberto() · ja_esta_aberto(caminho) · salvar() · enquadrar_camera(alvos) · motor_render("EEVEE")"""
