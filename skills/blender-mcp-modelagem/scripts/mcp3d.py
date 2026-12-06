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

VERSAO = "1.7.1"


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
def colecao(nome, dentro_de=None):
    """Pega (ou cria) uma coleção. Com dentro_de="V8", ela fica DENTRO da coleção V8 (subpasta)."""
    cena = bpy.context.scene
    col = bpy.data.collections.get(nome)
    if col is None:
        col = bpy.data.collections.new(nome)
    if dentro_de is None:
        if col.name not in [c.name for c in cena.collection.children_recursive]:
            cena.collection.children.link(col)
        return col
    pai = colecao(dentro_de) if isinstance(dentro_de, str) else dentro_de
    if col.name not in pai.children:
        for outro in [cena.collection] + list(bpy.data.collections):
            if outro != pai and col.name in outro.children:
                outro.children.unlink(col)
        pai.children.link(col)
    return col


def mover_para_colecao(alvos, nome, dentro_de=None):
    """Move objetos para a coleção 'nome' (tira das outras). Não mexe em posição nem animação."""
    destino = colecao(nome, dentro_de)
    lista = alvos if isinstance(alvos, (list, tuple)) else [alvos]
    for a in lista:
        o = obj(a) if isinstance(a, str) else a
        for velha in list(o.users_collection):
            if velha != destino:
                velha.objects.unlink(o)
        if o.name not in destino.objects:
            destino.objects.link(o)
    return destino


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
    bpy.context.view_layer.update()          # garante posições/rotações atualizadas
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
    bpy.context.view_layer.update()          # matrix_world só fica certa depois de atualizar a cena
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
# 9. CONJUNTOS DE MOTOR (pistão, biela, virabrequim, cilindro montado)
# ============================================================
# Convenção: o VIRABREQUIM corre no eixo Y. Pinos e moentes também ficam no eixo Y.
# Cada cilindro é inclinado em volta do eixo Y por 'angulo_cilindro' (0 = em pé;
# -45/+45 = as duas fileiras de um V de 90°). Ângulos do virabrequim também em volta de Y.

def _direcao(angulo_graus):
    """Vetor (x, 0, z) que sai do eixo do virabrequim no ângulo dado (0° = para cima, +90° = para +X)."""
    a = math.radians(angulo_graus)
    return Vector((math.sin(a), 0.0, math.cos(a)))


def pistao_completo(prefixo, col, diametro=86, altura=60, d_pino=22, comp_pino=70, segmentos=64):
    """
    Pistão + 3 anéis + pino, montados com o CENTRO DO PINO na origem e o pistão apontando para +Z.
    O pino fica no eixo Y (paralelo ao virabrequim). Devolve a lista de objetos (posicione com montar_cilindro).
    """
    r_topo = altura / 2
    pist = cilindro(f"{prefixo}_Pistao", diametro, altura, col=col, segmentos=segmentos)
    boolean(pist, cilindro("_rebaixo", diametro * 0.8, 2.1, centro=(0, 0, r_topo - 1 + 0.05), col=col, segmentos=segmentos))
    zs = [r_topo - 4 - 0.75 - k * 4.5 for k in range(3)]
    for k, z in enumerate(zs):
        boolean(pist, tubo(f"_can{k}", diametro + 1, diametro - 4, 1.5, centro=(0, 0, z), col=col, segmentos=segmentos))
    furo(pist, d_pino, diametro + 14, centro=(0, 0, 0), eixo="Y")
    aneis = [tubo(f"{prefixo}_Anel_{k + 1}", diametro, diametro - 3.6, 1.4, centro=(0, 0, z), col=col, segmentos=segmentos)
             for k, z in enumerate(zs)]
    for anel in aneis:
        origem_em(anel, (0, 0, 0))   # origem no CENTRO DO PINO, igual ao pistão: posicionar pelo pino leva o anel junto
    pino = cilindro(f"{prefixo}_Pino", d_pino - 0.1, comp_pino, eixo="Y", col=col, segmentos=32)
    bevel(pist, 0.5)
    for o in [pist, pino, *aneis]:
        suavizar(o)
    return [pist, *aneis, pino]


def biela_completa(nome, col, entre_centros=145, espessura=22, d_pino=22, olhal_pequeno=34,
                   olhal_grande=85, furo_grande=55):
    """
    Biela com o centro do OLHAL PEQUENO na origem, pendurada para -Z (olhal grande em z = -entre_centros).
    Espessura no eixo Y. Perfil "I" no corpo. Devolve o objeto.
    """
    L = entre_centros
    tubo("_olhal_p", olhal_pequeno, d_pino, espessura, eixo="Y", col=col, segmentos=48)
    tubo("_olhal_g", olhal_grande, furo_grande, espessura, centro=(0, 0, -L), eixo="Y", col=col)
    # corpo: entra na parede dos dois olhais (y fica no meio da espessura)
    z_cima = -(d_pino / 2 + (olhal_pequeno - d_pino) / 4)
    z_baixo = -L + (furo_grande / 2 + (olhal_grande - furo_grande) / 4)
    lc, lb = olhal_pequeno * 0.24, olhal_grande * 0.19
    corpo = [(-lc, z_cima), (lc, z_cima), (lb, z_baixo), (-lb, z_baixo)]
    b = perfil_extrudado(nome, corpo, espessura - 0.2, plano="XZ", col=col)   # 0,2 mm mais fino: evita faces coplanares
    miolo = [(-lc * 0.5, z_cima - 10), (lc * 0.5, z_cima - 10), (lb * 0.6, z_baixo + 9), (-lb * 0.6, z_baixo + 9)]
    prof = espessura * 0.27
    for lado in (+1, -1):
        boolean(b, perfil_extrudado("_bolso", miolo, prof + 0.1,
                                    centro=(0, lado * ((espessura - 0.2) / 2 - prof / 2 + 0.05), 0), plano="XZ", col=col))
    boolean(b, "_olhal_p", "UNION")
    boolean(b, "_olhal_g", "UNION")
    bevel(b, 0.8)
    suavizar(b)
    return b


def _envoltoria_circulos(circulos, pontos_por_circulo=40):
    """Contorno convexo (em ordem) que envolve vários círculos [((x, z), raio), ...] — mm."""
    pts = []
    for (x0, z0), r in circulos:
        for i in range(pontos_por_circulo):
            a = 2 * math.pi * i / pontos_por_circulo
            pts.append((x0 + r * math.cos(a), z0 + r * math.sin(a)))
    pts = sorted(set((round(x, 4), round(z, 4)) for x, z in pts))
    def cruz(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    baixo, cima = [], []
    for p_ in pts:
        while len(baixo) >= 2 and cruz(baixo[-2], baixo[-1], p_) <= 0:
            baixo.pop()
        baixo.append(p_)
    for p_ in reversed(pts):
        while len(cima) >= 2 and cruz(cima[-2], cima[-1], p_) <= 0:
            cima.pop()
        cima.append(p_)
    return baixo[:-1] + cima[:-1]


def virabrequim(nome, col, angulos_moentes, curso=86, passo=100, d_mancal=60, d_moente=54.8,
                comp_moente=46, esp_braco=14, centro=(0, 0, 0)):
    """
    Virabrequim no eixo Y. Um moente por item de 'angulos_moentes' (graus em volta de Y),
    raio = curso/2. Moente k centrado em y = k*passo + comp_moente/2 (relativo a 'centro').
    Braços (webs) dos dois lados de cada moente e munhões (mancais) entre eles.
    Devolve o objeto e uma lista com o centro (mm) de cada moente.
    """
    r = curso / 2
    cx, cy, cz = centro
    pecas, centros = [], []
    n = len(angulos_moentes)
    for k, ang in enumerate(angulos_moentes):
        yk = cy + k * passo + comp_moente / 2
        d = _direcao(ang)
        pm = (cx + d.x * r, yk, cz + d.z * r)
        centros.append(pm)
        pecas.append(cilindro(f"_moente{k}", d_moente, comp_moente + 0.6, centro=pm, eixo="Y", col=col, segmentos=48))
        # braço (web): contorno arredondado que abraça o eixo e o moente (envoltória de 2 círculos)
        contorno = _envoltoria_circulos([((cx, cz), d_mancal / 2 + 8), ((pm[0], pm[2]), d_moente / 2 + 7)])
        for lado in (-1, +1):
            yb = yk + lado * (comp_moente / 2 + esp_braco / 2)
            pecas.append(perfil_extrudado(f"_braco{k}{lado}", contorno, esp_braco,
                                          centro=(0, yb, 0), plano="XZ", col=col))
    # munhões (eixo principal): SÓ fora dos braços de cada moente — entre os braços giram as bielas
    limites = []
    for k in range(n):
        yk = cy + k * passo + comp_moente / 2
        limites.append((yk - comp_moente / 2 - esp_braco, yk + comp_moente / 2 + esp_braco))
    trechos = [(limites[0][0] - 25, limites[0][0])]
    for k in range(n - 1):
        trechos.append((limites[k][1], limites[k + 1][0]))
    trechos.append((limites[-1][1], limites[-1][1] + 25))
    for i, (ya, yb) in enumerate(trechos):
        if yb - ya > 0.5:
            pecas.append(cilindro(f"_munhao{i}", d_mancal, (yb - ya) + 0.6, centro=(cx, (ya + yb) / 2, cz),
                                  eixo="Y", col=col, segmentos=48))
    v = juntar(nome, pecas, col=col)
    bevel(v, 0.8)
    suavizar(v)
    return v, centros


def centros_moentes(angulos_moentes, curso=86, passo=100, comp_moente=46, centro=(0, 0, 0)):
    """Recalcula o centro (mm) de cada moente — use nas etapas seguintes ao virabrequim
    (cada chamada do MCP começa com o Python vazio, então a lista não fica guardada)."""
    r = curso / 2
    cx, cy, cz = centro
    out = []
    for k, ang in enumerate(angulos_moentes):
        d = _direcao(ang)
        out.append((round(cx + d.x * r, 4), cy + k * passo + comp_moente / 2, round(cz + d.z * r, 4)))
    return out


def esconder_colecao(nome):
    """Esconde (sem apagar) todos os objetos de uma coleção. Devolve quantos escondeu."""
    if nome not in bpy.data.collections:
        return 0
    objs = list(bpy.data.collections[nome].all_objects)
    for o in objs:
        o.hide_set(True)
        o.hide_render = True
    return len(objs)


def montar_cilindro(pecas_pistao, biela, centro_moente, angulo_cilindro, centro_virabrequim, entre_centros=145):
    """
    Coloca um pistão (lista de pistao_completo) e uma biela (biela_completa) na posição certa:
      • o pino fica no eixo do cilindro, na distância certa do virabrequim (cinemática real);
      • a biela gira para o olhal grande cair EXATAMENTE no centro do moente.
    centro_moente e centro_virabrequim em mm (o y do moente define o y do cilindro).
    Devolve (centro_do_pino_mm, angulo_da_biela_graus, erro_mm) — erro deve ser ~0.
    """
    C = Vector(centro_virabrequim)
    M = Vector(centro_moente)
    C.y = M.y
    ax = _direcao(angulo_cilindro)
    rel = M - C
    a = rel.dot(ax)                                   # quanto do moente cai na direção do cilindro
    lat = (rel - ax * a).length                       # e quanto fica de lado
    s = a + math.sqrt(max(entre_centros ** 2 - lat ** 2, 0.0))
    pino = C + ax * s
    v = M - pino
    ang_biela = math.degrees(math.atan2(-v.x, -v.z))
    for o in pecas_pistao:
        o.rotation_euler = (0, math.radians(angulo_cilindro), 0)
        o.location = _vec_mm(pino)
    biela.rotation_euler = (0, math.radians(ang_biela), 0)
    biela.location = _vec_mm(pino)
    # confere: onde ficou o centro do olhal grande?
    bpy.context.view_layer.update()
    olhal = biela.matrix_world @ Vector((0, 0, -mm(entre_centros)))
    erro = round((olhal * 1000 - M).length, 3)
    return tuple(round(c, 2) for c in pino), round(ang_biela, 2), erro


# ============================================================
# 10. CARCAÇA DO MOTOR EM V (bloco, cabeçotes, cárter) E CORTE AO VIVO
# ============================================================
# Mesma convenção do motor: virabrequim no eixo Y, centro em 'centro'; fileira A em -angulo_banco e
# B em +angulo_banco (graus, em volta de Y). 's' = distância ao longo do eixo do cilindro, a partir do
# eixo do virabrequim. Medidas em mm.

def _alinhar_ao_cilindro(o, angulo, y, s_meio, centro):
    """Gira o objeto para o eixo do cilindro e põe o meio dele em 's_meio' (mm) desse eixo."""
    C = Vector(centro)
    C.y = y
    pos = C + _direcao(angulo) * s_meio
    o.rotation_euler = (0, math.radians(angulo), 0)
    o.location = _vec_mm(pos)
    bpy.context.view_layer.update()
    return o


def _extensao_y(ys_a, ys_b, diametro, parede):
    todos = list(ys_a) + list(ys_b)
    return min(todos) - diametro / 2 - parede - 8, max(todos) + diametro / 2 + parede + 8


def bloco_motor_v(col, ys_a, ys_b, centro=(0, 0, 150), angulo_banco=45, diametro=86, deck=222,
                  parede=9, raio_carcaca=95, d_mancal=60, nome="Bloco"):
    """
    Bloco em V: duas "torres" inclinadas (uma por fileira) + carcaça do virabrequim, com:
      • um furo (camisa) por cilindro, Ø diametro+1, do fundo até o 'deck' (topo, em s);
      • cavidade do virabrequim (cilindro no eixo Y, raio 'raio_carcaca') aberta embaixo para o cárter;
      • furo dos mancais (Ø d_mancal+1) atravessando as paredes da frente e de trás.
    ys_a / ys_b = y (mm) de cada cilindro das fileiras A e B.
    Devolve o objeto. Trilho do cárter (base do bloco) fica em z = centro_z - raio_carcaca - 5.
    """
    cx, cy, cz = centro
    y0, y1 = _extensao_y(ys_a, ys_b, diametro, parede)
    comp = y1 - y0
    ym = (y0 + y1) / 2
    largura = diametro + 2 * parede + 6
    z_trilho = cz - raio_carcaca - 5
    alto_carc = cz + 60 - z_trilho
    b = caixa(nome, 2 * (raio_carcaca + parede), comp, alto_carc, centro=(cx, ym, z_trilho + alto_carc / 2), col=col)
    for ang in (-angulo_banco, angulo_banco):
        t = caixa("_torre", largura, comp, deck, col=col)
        _alinhar_ao_cilindro(t, ang, ym, deck / 2, centro)
        boolean(b, t, "UNION")
    # cavidade do virabrequim (paredes da frente e de trás ficam) + abertura de baixo
    interno = comp - 2 * parede
    boolean(b, cilindro("_cavidade", 2 * raio_carcaca, interno, centro=(cx, ym, cz), eixo="Y", col=col))
    boolean(b, caixa("_abertura", 2 * raio_carcaca, interno, cz - z_trilho + 1,
                     centro=(cx, ym, (z_trilho + cz) / 2 - 0.5), col=col))
    boolean(b, cilindro("_mancais", d_mancal + 1, comp + 2, centro=(cx, ym, cz), eixo="Y", col=col))
    # camisas (furos dos cilindros): do meio da cavidade até passar o deck
    s_ini = 40
    for ang, ys in ((-angulo_banco, ys_a), (angulo_banco, ys_b)):
        for y in ys:
            f = cilindro("_camisa", diametro + 1, deck + 1 - s_ini, col=col)
            _alinhar_ao_cilindro(f, ang, y, (deck + 1 + s_ini) / 2, centro)
            boolean(b, f)
    bevel(b, 1.5)
    return b


def cabecotes_v(col, ys_a, ys_b, centro=(0, 0, 150), angulo_banco=45, diametro=86, deck=222, parede=9,
                altura_cabecote=55, altura_tampa=38):
    """Cabeçote + tampa de válvulas em cada fileira, apoiados no deck. Devolve dict com os 4 objetos."""
    y0, y1 = _extensao_y(ys_a, ys_b, diametro, parede)
    comp, ym = y1 - y0, (y0 + y1) / 2
    largura = diametro + 2 * parede + 6
    feitos = {}
    for letra, ang in (("A", -angulo_banco), ("B", angulo_banco)):
        c = caixa(f"Cabecote_{letra}", largura, comp, altura_cabecote, col=col)
        _alinhar_ao_cilindro(c, ang, ym, deck + altura_cabecote / 2, centro)
        bevel(c, 2.0)
        t = caixa(f"Tampa_Valvulas_{letra}", largura - 18, comp - 24, altura_tampa, col=col)
        _alinhar_ao_cilindro(t, ang, ym, deck + altura_cabecote + altura_tampa / 2, centro)
        bevel(t, 8.0, segmentos=4)
        suavizar(t, 40)
        feitos[c.name], feitos[t.name] = c, t
    return feitos


def carter(col, ys_a, ys_b, centro=(0, 0, 150), diametro=86, parede=9, raio_carcaca=95, profundidade=45,
           espessura=4, nome="Carter"):
    """Cárter (bandeja de óleo) oca, aberta em cima, encostada no trilho do bloco."""
    cx, cy, cz = centro
    y0, y1 = _extensao_y(ys_a, ys_b, diametro, parede)
    comp, ym = y1 - y0, (y0 + y1) / 2
    z_trilho = cz - raio_carcaca - 5
    larg = 2 * (raio_carcaca + parede)
    o = caixa(nome, larg, comp, profundidade, centro=(cx, ym, z_trilho - profundidade / 2), col=col)
    boolean(o, caixa("_oco", larg - 2 * espessura, comp - 2 * espessura, profundidade,
                     centro=(cx, ym, z_trilho - profundidade / 2 + espessura + 0.5), col=col))
    bevel(o, 3.0)
    return o


def corte_ao_vivo(alvos, ate_y, col=None, nome_caixa="Corte_Caixa"):
    """
    Corte de "vitrine": tira a parte da frente (y menor que 'ate_y', mm) das peças, SEM apagar nada.
    É um modificador Boolean ao vivo chamado "Corte" em cada peça; ligue/desligue com corte(True/False).
    """
    objs = [obj(a) if isinstance(a, str) else a for a in alvos]
    if col is None:
        col = objs[0].users_collection[0]
    mins, maxs = zip(*[_caixa_mundo(o) for o in objs])
    x0, x1 = min(v.x for v in mins) * 1000 - 20, max(v.x for v in maxs) * 1000 + 20
    z0, z1 = min(v.z for v in mins) * 1000 - 20, max(v.z for v in maxs) * 1000 + 20
    yini = min(v.y for v in mins) * 1000 - 20
    cx_ = caixa(nome_caixa, x1 - x0, ate_y - yini, z1 - z0, centro=((x0 + x1) / 2, (yini + ate_y) / 2, (z0 + z1) / 2), col=col)
    cx_.display_type = "WIRE"
    cx_.hide_render = True
    cx_.hide_set(True)
    for o in objs:
        m = o.modifiers.get("Corte") or o.modifiers.new("Corte", "BOOLEAN")
        m.operation, m.solver, m.object = "DIFFERENCE", "EXACT", cx_
    return cx_


def _aplicar_so(o, mod):
    """Aplica SÓ este modificador (os outros ficam desligados na hora e continuam editáveis depois)."""
    outros = [(m_, m_.show_viewport) for m_ in o.modifiers if m_ != mod]
    for m_, _ in outros:
        m_.show_viewport = False
    mod.show_viewport = True
    _aplicar_modificador(o, mod)
    for m_, estava in outros:
        m_.show_viewport = estava


def dividir_frente_tras(alvos, ate_y, col_frente="Carcaca_Frente", dentro_de="V8", sobrepostas=False):
    """
    Divide cada peça em DUAS peças de verdade no plano y = ate_y (mm):
      • a de trás mantém o nome (ex.: "Bloco");
      • a da frente vira "<nome>_Frente" na subpasta col_frente (dentro de 'dentro_de').
    Esconder/mostrar a subpasta da frente = abrir/fechar o motor. Bevel e materiais continuam.
    Se a peça já tiver o corte antigo (modificador "Corte"), ele é convertido e a caixa é apagada.
    sobrepostas=True: para peças feitas de pedaços que se atravessam (parafuso + arruela, canos
    entrando no coletor). Sem isso o boolean se perde e some com pedaços inteiros.
    """
    objs = [obj(a) if isinstance(a, str) else a for a in alvos]
    cf = colecao(col_frente, dentro_de)
    caixas = set()
    mins, maxs = zip(*[_caixa_mundo(o) for o in objs])
    x0, x1 = min(v.x for v in mins) * 1000 - 20, max(v.x for v in maxs) * 1000 + 20
    z0, z1 = min(v.z for v in mins) * 1000 - 20, max(v.z for v in maxs) * 1000 + 20
    yini = min(v.y for v in mins) * 1000 - 20
    feitas = []
    for o in objs:
        if bpy.data.objects.get(o.name + "_Frente"):
            continue
        antigo = o.modifiers.get("Corte")
        if antigo is not None:
            caixas.add(antigo.object)
            o.modifiers.remove(antigo)
        cx_ = caixa("_divisor", x1 - x0, ate_y - yini, z1 - z0,
                    centro=((x0 + x1) / 2, (yini + ate_y) / 2, (z0 + z1) / 2), col=cf)
        cx_.hide_set(True)
        f = o.copy()
        f.data = o.data.copy()
        f.name = o.name + "_Frente"
        f.animation_data_clear()
        cf.objects.link(f)
        for alvo, op in ((f, "INTERSECT"), (o, "DIFFERENCE")):
            md = alvo.modifiers.new("_Divide", "BOOLEAN")
            md.operation, md.solver, md.object = op, "EXACT", cx_
            md.use_self = md.use_hole_tolerant = sobrepostas
            alvo.modifiers.move(len(alvo.modifiers) - 1, 0)   # corta ANTES do bevel
            _aplicar_so(alvo, md)
        apagar(cx_)
        feitas.append(f.name)
    for c in caixas:
        if c is not None and c.name in bpy.data.objects and not any(
                ob.type == "MESH" and ob.modifiers.get("Corte") for ob in bpy.data.objects):
            apagar(c)
    return feitas


def corte(ligado=True):
    """Liga/desliga o corte de vitrine em todas as peças que têm o modificador "Corte"."""
    n = 0
    for o in bpy.data.objects:
        m = o.modifiers.get("Corte") if o.type == "MESH" else None
        if m is not None:
            m.show_viewport = m.show_render = ligado
            n += 1
    return n


def encostos(moveis, fixos, quadros=None):
    """
    Peças que ENCOSTAM/ATRAVESSAM outras (superfícies se cruzando), quadro a quadro.
      moveis / fixos: nome de coleção (inclui subcoleções), lista de nomes ou objetos.
      quadros: lista de quadros da animação (None = só o quadro atual).
    Imprime e devolve a lista de encostos [(movel, fixo, [quadros])]. Vazia = nada bate.
    Não acusa peça totalmente DENTRO de outra sem tocar a superfície (raro em montagem).
    """
    from mathutils.bvhtree import BVHTree

    def _objs(x):
        if isinstance(x, str) and x in bpy.data.collections:
            return [o for o in bpy.data.collections[x].all_objects if o.type == "MESH" and not o.hide_get()]
        lista = x if isinstance(x, (list, tuple)) else [x]
        return [obj(a) if isinstance(a, str) else a for a in lista]

    def _arvore(o, dg):
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        mw = o.matrix_world
        arv = BVHTree.FromPolygons([mw @ v.co for v in me.vertices], [tuple(p_.vertices) for p_ in me.polygons])
        ev.to_mesh_clear()
        return arv

    cena = bpy.context.scene
    atual = cena.frame_current
    lista_q = quadros if quadros else [atual]
    mov, fix = _objs(moveis), _objs(fixos)
    # o corte de vitrine esconde metade das peças: desliga durante a checagem (senão a metade cortada não conta)
    cortes = [(o.modifiers["Corte"], o.modifiers["Corte"].show_viewport) for o in mov + fix
              if o.type == "MESH" and o.modifiers.get("Corte")]
    for md, _ in cortes:
        md.show_viewport = False
    achados = {}
    arv_fix = None
    for q in lista_q:
        cena.frame_set(q)
        dg = bpy.context.evaluated_depsgraph_get()
        if arv_fix is None or quadros:
            arv_fix = {f.name: _arvore(f, dg) for f in fix}
        for o in mov:
            t = _arvore(o, dg)
            for nome, tf in arv_fix.items():
                if nome != o.name and t.overlap(tf):
                    achados.setdefault((o.name, nome), []).append(q)
    cena.frame_set(atual)
    for md, estava in cortes:
        md.show_viewport = estava
    saida = [(a, b, qs) for (a, b), qs in achados.items()]
    print(f"[encostos] {len(mov)} móveis × {len(fix)} fixos em {len(lista_q)} quadro(s): {len(saida)} encosto(s)"
          + (" → OK" if not saida else " → VERIFICAR"))
    for a, b, qs in saida[:30]:
        print(f"   {a} × {b} nos quadros {qs[:8]}")
    return saida


# ============================================================
# 12. ACABAMENTO DE RENDER DO V8 (detalhes, peças que faltam, materiais, chanfro, estúdio)
# ============================================================
# Tudo aqui segue a mesma convenção do motor (receitas 7 e 8): virabrequim no eixo Y,
# fileira A em -45°, B em +45°, 's' = distância ao longo do cilindro, 'lado' = distância
# perpendicular (no eixo X local da fileira). Medidas em mm.
# Peças criadas por estas funções recebem a marca _MARCA: rodar de novo APAGA e refaz (não duplica).

_MARCA = "mcp3d_detalhe_v8"
AVANCO_FRENTE = 14        # mm: tampa da distribuição, polias, correia e ventoinha vão 14 mm para a frente
                          # para caber a corrente de distribuição entre o bloco e a tampa
_cont_nomes = [0]


def _u(nome):
    """Nome único para peça temporária (as primitivas substituem peça de MESMO nome na coleção)."""
    _cont_nomes[0] += 1
    return f"{nome}.{_cont_nomes[0]}"


def _marcar(o):
    o[_MARCA] = True
    return o


def _no_banco(o, ang, y, s, lado=0.0, centro=(0, 0, 150)):
    """Coloca uma peça feita "em pé" (eixo Z local) no banco: Z local vira o eixo do cilindro,
    X local vira o 'lado'. Para a fileira A (ang < 0) o lado de DENTRO do V é +lado; para B é -lado."""
    a = math.radians(ang)
    o.rotation_euler = (0, a, 0)
    o.location = _vec_mm(_ponto_banco(ang, y, s, lado, centro))
    return o


def _ponto_banco(ang, y, s, lado=0.0, centro=(0, 0, 150)):
    a = math.radians(ang)
    d = Vector((math.sin(a), 0, math.cos(a)))
    n = Vector((math.cos(a), 0, -math.sin(a)))
    c = Vector(centro)
    c.y = y
    return c + d * s + n * lado


def tubo_curvo(nome, pontos, diametro, col="Coleção", resolucao=12):
    """Cano dobrado passando pelos 'pontos' (lista de (x, y, z) em mm), com pontas fechadas.
    Bom para coletores, mangueiras, fios. Vira malha comum (dá para cortar/juntar)."""
    cu = bpy.data.curves.new(_u("_tubo_curvo"), "CURVE")
    cu.dimensions = "3D"
    cu.resolution_u = resolucao
    cu.bevel_mode = "ROUND"
    cu.bevel_depth = mm(diametro) / 2
    cu.bevel_resolution = 4
    cu.use_fill_caps = True
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(len(pontos) - 1)
    for bp, p_ in zip(sp.bezier_points, pontos):
        bp.co = _vec_mm(p_)
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    tmp = bpy.data.objects.new(_u("_tubo_curvo"), cu)
    bpy.context.scene.collection.objects.link(tmp)
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    malha = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg), depsgraph=dg)
    bpy.data.objects.remove(tmp, do_unlink=True)
    bpy.data.curves.remove(cu)
    bm = bmesh.new()
    bm.from_mesh(malha)
    bpy.data.meshes.remove(malha)
    # a curva faz a tampa da ponta como peça solta: costura com o cano (malha fechada = corte limpo)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=mm(0.01))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _objeto_de_bmesh(nome, bm, col)


def _parafuso(col, chave, altura, centro=(0, 0, 0), eixo="Z"):
    """Cabeça sextavada com arruela embaixo (peça solta; depois junte várias com juntar)."""
    p_ = prisma_hexagonal(_u("_paraf"), chave, altura, centro=(0, 0, 0), eixo="Z", col=col)
    a_ = cilindro(_u("_arruela"), chave * 1.35, 1.0, centro=(0, 0, -altura / 2 - 0.4), segmentos=20, col=col)
    junto = juntar(_u("_parafuso"), [p_, a_], col=col)
    if eixo.upper() != "Z":
        junto.data.transform(_GIRO_EIXO[eixo.upper()])
    junto.location = _vec_mm(centro)
    return junto


def _anel_escalonado(col, y_ini, y_fim, centro_xz, camadas):
    """Pilha de discos ocos ao longo de Y (polia com canais). camadas = [(d_ext, d_int, largura), ...]."""
    pecas, y = [], y_ini
    passo = -1 if y_fim < y_ini else 1
    for d_e, d_i, larg in camadas:
        yc = y + passo * larg / 2
        pecas.append(tubo(_u("_disco"), d_e, d_i, larg + 0.02, centro=(centro_xz[0], yc, centro_xz[1]), eixo="Y",
                          segmentos=96, col=col))
        y += passo * larg
    return pecas


def detalhes_v8(col_tras="Detalhes", col_coletores="Coletores", col_frente="Carcaca_Frente", dentro_de="V8",
                ys_a=(11, 111, 211, 311), ys_b=(35, 135, 235, 335), centro=(0, 0, 150), angulo_banco=45,
                diametro=86, deck=222, parede=9, raio_carcaca=95, altura_cabecote=55, altura_tampa=38,
                ate_y=173, virabrequim="Virabrequim", col_girando="Virabrequim", turbo=False):
    """
    Detalhes de render e peças que faltavam no V8 (mesmas medidas das receitas 7 e 8):
      • juntas do cabeçote, flange + 8 parafusos de cada lado da tampa, aletas e tampa de óleo;
      • nervuras e selos (bujões de latão) no bloco; flange, parafusos, nervuras e bujão do cárter;
      • velas (cachimbos) e coletores de ESCAPE (um por fileira) + coletor de ADMISSÃO com borboleta;
      • tampa da distribuição na frente; POLIA e VOLANTE presos ao virabrequim (giram junto).
    As peças fixas que atravessam o plano y = ate_y são divididas em trás/frente como a carcaça.
    Rodar de novo apaga os detalhes antigos e refaz. Devolve {coleção: [nomes]}.
    """
    # --- limpa a rodada anterior ---------------------------------------------------------
    for o in [o for o in bpy.data.objects if o.get(_MARCA)]:
        apagar(o)
    ct = colecao(col_tras, dentro_de)
    cc = colecao(col_coletores, dentro_de)
    cf = colecao(col_frente, dentro_de)
    cg = colecao(col_girando, dentro_de)
    cx, cy, cz = centro
    y0, y1 = _extensao_y(ys_a, ys_b, diametro, parede)
    comp, ym = y1 - y0, (y0 + y1) / 2
    largura = diametro + 2 * parede + 6
    z_trilho = cz - raio_carcaca - 5
    meia_larg_bloco = raio_carcaca + parede
    s_cab, s_tampa = deck + altura_cabecote, deck + altura_cabecote + altura_tampa
    bancos = (("A", -angulo_banco, ys_a), ("B", angulo_banco, ys_b))
    fixas = {}          # nome -> coleção de trás

    def guarda(nome, pecas, col):
        o = juntar(nome, pecas, col=col)
        fixas[o.name] = col
        return o

    # --- juntas do cabeçote (aparecem como uma linha escura entre bloco e cabeçote) -------
    juntas = []
    for _, ang, _ys in bancos:
        j = caixa(_u("_junta"), largura + 3, comp + 3, 1.6, col=ct)
        _no_banco(j, ang, ym, deck, 0, centro)
        furos_j = [cilindro(_u("_furo_junta"), diametro + 2, 4, col=ct) for _y in _ys]
        for f_, yy in zip(furos_j, _ys):
            _no_banco(f_, ang, yy, deck, 0, centro)
        for f_ in _furos_varetas(ct, ys_a, ys_b, angulo_banco, centro):
            if (f_.location.x < 0) == (ang < 0):
                furos_j.append(f_)
            else:
                apagar(f_)                                  # é da outra bancada
        juntas.append(_resolver(_u("_junta_f"), [j], furos_j, ct))
    guarda("Juntas_Cabecote", juntas, ct)

    # --- tampa de válvulas: flange, parafusos, aletas, tampa de óleo ----------------------
    flanges, parafs, aletas = [], [], []
    comp_tampa = comp - 24
    ys_paraf = [ym - comp_tampa / 2 + 20 + i * (comp_tampa - 40) / 7 for i in range(8)]
    for _, ang, _ys in bancos:
        f = caixa(_u("_flange"), largura - 2, comp_tampa + 12, 4, col=ct)
        _no_banco(f, ang, ym, s_cab + 2, 0, centro)
        vao = caixa(_u("_vao_flange"), largura - 12, comp_tampa + 2, 8, col=ct)   # vazada: varetas e molas passam
        _no_banco(vao, ang, ym, s_cab + 2, 0, centro)
        flanges.append(_resolver(_u("_flange_v"), [f], [vao], ct))
        for yy in ys_paraf:
            for lado in (-50, 50):
                pf = _parafuso(ct, 7, 4)
                parafs.append(_no_banco(pf, ang, yy, s_cab + 4 + 2.7, lado, centro))
        for lado in (-24, -12, 0, 12, 24):
            al = caixa(_u("_aleta"), 4, comp_tampa - 180, 6, col=ct)
            aletas.append(_no_banco(al, ang, ym - 10, s_tampa + 2, lado, centro))
    guarda("Flanges_Tampa", flanges, ct)
    guarda("Parafusos_Tampas", parafs, ct)
    guarda("Aletas_Tampas", aletas, ct)
    t1 = cilindro(_u("_tampa_oleo"), 36, 12, segmentos=48, col=ct)
    t2 = cilindro(_u("_tampa_oleo2"), 26, 5, centro=(0, 0, 8), segmentos=48, col=ct)
    t3 = torus(_u("_tampa_oleo3"), 36, 4, centro=(0, 0, 6), segmentos=48, segmentos_tubo=8, col=ct)
    to = juntar("Tampa_Oleo", [t1, t2, t3], col=ct)
    _no_banco(to, -angulo_banco, ym - comp_tampa / 2 + 28, s_tampa + 5.5, 0, centro)
    fixas[to.name] = ct

    # --- bloco: nervuras laterais e selos de latão -----------------------------------------
    nerv, selos = [], []
    for sinal in (-1, 1):
        xb = sinal * meia_larg_bloco
        for yy in (y0 + 30, ym - 112, ym - 12, ym + 88, y1 - 30):
            pts = [(xb - sinal * 1, z_trilho + 8), (xb + sinal * 6, z_trilho + 14),
                   (xb + sinal * 6, z_trilho + 112), (xb - sinal * 1, z_trilho + 122)]
            if sinal > 0:
                pts.reverse()
            nerv.append(perfil_extrudado(_u("_nervura"), pts, 8, centro=(0, yy, 0), plano="XZ", col=ct))
        for yy in ((ym - 62, ym + 38, ym + 138) if sinal < 0 else (ym + 38, ym + 138)):   # lado B: filtro de óleo
            selos.append(cilindro(_u("_selo"), 30, 3, centro=(xb + sinal * 0.5, yy, z_trilho + 70), eixo="X",
                                  segmentos=40, col=ct))
    guarda("Nervuras_Bloco", nerv, ct)
    guarda("Selos_Bloco", selos, ct)

    # --- cárter: flange com parafusos, nervuras, bujão ------------------------------------
    fl = caixa("Flange_Carter", 2 * meia_larg_bloco + 24, comp + 24, 6, centro=(cx, ym, z_trilho), col=ct)
    boolean(fl, caixa(_u("_vao"), 2 * raio_carcaca + 10, comp - 8, 8, centro=(cx, ym, z_trilho), col=ct))
    fixas[fl.name] = ct
    pc = []
    for i in range(8):
        yy = y0 + 12 + i * (comp - 24) / 7
        for sinal in (-1, 1):
            pc.append(_parafuso(ct, 8, 4, centro=(sinal * (meia_larg_bloco + 7), yy, z_trilho - 3 - 2.4), eixo="Z"))
    for yy in (y0 - 6, y1 + 6):
        for xx in (-60, 0, 60):
            pc.append(_parafuso(ct, 8, 4, centro=(xx, yy, z_trilho - 3 - 2.4), eixo="Z"))
    for o in pc:      # cabeça para baixo
        o.rotation_euler = (math.pi, 0, 0)
    guarda("Parafusos_Carter", pc, ct)
    z_fundo = z_trilho - 45
    v2 = "Carter" in bpy.data.objects and obj("Carter").get("mcp3d_v2")
    z_poco = -55 if v2 else z_fundo                    # carter_v2: poço fundo atrás
    nc = [caixa(_u("_nerv_carter"), 2 * meia_larg_bloco - 30, 6, 4, centro=(cx, yy, z_fundo - 1.5), col=ct)
          for yy in ((y0 + 70, y0 + 160) if v2 else (y0 + 70, y0 + 160, y0 + 250, y0 + 340))]
    if v2:
        nc += [caixa(_u("_nerv_poco"), 2 * meia_larg_bloco - 30, 6, 4, centro=(cx, yy, z_poco - 1.5), col=ct)
               for yy in (y0 + 335, y0 + 375)]
    guarda("Nervuras_Carter", nc, ct)
    bj = _parafuso(ct, 17, 6, centro=(cx, y1 - 40, z_poco - 3.7), eixo="Z")
    bj.rotation_euler = (math.pi, 0, 0)          # arruela para cima, encostada no fundo do cárter
    guarda("Bujao_Carter", [bj], ct)

    # --- velas (cachimbos de borracha no lado de fora de cada cabeçote) -------------------
    velas = []
    for _, ang, ys in bancos:
        fora = -1 if ang < 0 else 1           # lado de FORA do V
        for yy in ys:
            v1 = cilindro(_u("_cachimbo"), 16, 38, eixo="X", segmentos=32, col=ct)
            v2 = cilindro(_u("_colar"), 21, 6, centro=(-fora * 13, 0, 0), eixo="X", segmentos=32, col=ct)
            v3 = cilindro(_u("_ponta"), 10, 10, centro=(fora * 22, 0, 0), eixo="X", segmentos=24, col=ct)
            vj = juntar(_u("_vela"), [v1, v2, v3], col=ct)
            velas.append(_no_banco(vj, ang, yy + 34, s_cab - 15, fora * (largura / 2 + 18), centro))
    guarda("Velas", velas, ct)

    # --- escape: flange por porta + cano por cilindro + coletor que sai por trás ----------
    for letra, ang, ys in bancos:
        fora = -1 if ang < 0 else 1
        xs = fora * 250
        pecas = []
        for yy in ys:
            fp = caixa(_u("_flange_esc"), 6, 44, 46, col=cc)
            pecas.append(_no_banco(fp, ang, yy, s_cab - 27, fora * (largura / 2 + 3), centro))
            for dy, ds in ((-14, -15), (14, 15)):          # 2 parafusos por flange, cabeça para fora
                pf = _parafuso(cc, 9, 5, eixo="X")
                if fora < 0:
                    pf.data.transform(Matrix.Rotation(math.pi, 4, "Z"))
                pecas.append(_no_banco(pf, ang, yy + dy, s_cab - 27 + ds, fora * (largura / 2 + 6 + 2.9), centro))
            p0 = _ponto_banco(ang, yy, s_cab - 27, fora * (largura / 2 - 5), centro)
            p1 = _ponto_banco(ang, yy, s_cab - 27, fora * (largura / 2 + 35), centro)
            pts = [tuple(p0), tuple(p1), (xs, yy, cz + 55), (xs, yy, cz + 22)]
            pecas.append(tubo_curvo(_u("_cano"), pts, 38, col=cc))
        ymin, ymax = min(ys), max(ys)
        if turbo:      # corre para a FRENTE e entra na turbina (turbos_v8: turbos na frente, estilo Banks)
            fim_col = [(xs, ymax + 22, cz + 15), (xs, ymin, cz + 15), (xs + fora * 12, ymin - 30, cz - 10),
                       (xs + fora * 14, -35, cz - 45), (xs + fora * 22, -35, cz - 50)]   # entra por baixo na turbina
        else:          # sai por trás, para baixo
            fim_col = [(xs, ymin - 22, cz + 15), (xs, ymax, cz + 15), (xs, y1 + 10, cz - 5), (xs, y1 + 90, cz - 40)]
        pecas.append(tubo_curvo(_u("_coletor"), fim_col, 54, col=cc))
        guarda(f"Escape_{letra}", pecas, cc)

    # --- admissão: plenum no meio do V + 8 dutos + corpo de borboleta na frente ------------
    z_pl = cz + 195
    pecas = [cilindro(_u("_plenum"), 90, comp - 100, centro=(cx, ym - 8, z_pl), eixo="Y", col=cc)]
    for _, ang, ys in bancos:
        dentro = 1 if ang < 0 else -1          # +lado = dentro do V na fileira A
        sx = -1 if ang < 0 else 1
        for yy in ys:
            p0 = _ponto_banco(ang, yy, s_cab - 27, dentro * (largura / 2 - 5), centro)
            p1 = _ponto_banco(ang, yy, s_cab - 27, dentro * (largura / 2 + 25), centro)
            pts = [tuple(p0), tuple(p1), (sx * 60, yy, z_pl + 27), (sx * 22, yy, z_pl + 6)]
            pecas.append(tubo_curvo(_u("_duto"), pts, 36, col=cc))
    y_pl0 = ym - 8 - (comp - 100) / 2
    pecas.append(cilindro(_u("_borboleta"), 70, 40, centro=(cx, y_pl0 - 18, z_pl), eixo="Y", col=cc))
    pecas.append(tubo(_u("_boca"), 80, 62, 8, centro=(cx, y_pl0 - 40, z_pl), eixo="Y", col=cc))
    guarda("Coletor_Admissao", pecas, cc)

    # --- tampa da distribuição (só existe na frente) ---------------------------------------
    av = AVANCO_FRENTE
    perfil = [(-70, z_trilho + 12), (70, z_trilho + 12), (95, cz - 30), (95, cz + 40), (80, cz + 150),
              (55, cz + 195), (-55, cz + 195), (-80, cz + 150), (-95, cz + 40), (-95, cz - 30)]   # cobre a corrente
    td = perfil_extrudado("Tampa_Distribuicao_Frente", perfil, 8, centro=(0, y0 - 4 - av, 0), plano="XZ", col=cf)
    furo(td, 46, 20, (cx, y0 - 4 - av, cz), eixo="Y")
    ptd = [_parafuso(cf, 8, 4, centro=(xx, y0 - 8 - av - 2.4, zz), eixo="Y")
           for xx, zz in ((-80, z_trilho + 45), (80, z_trilho + 45), (-85, cz + 35), (85, cz + 35),
                          (-80, cz + 140), (80, cz + 140), (-40, cz + 185), (40, cz + 185))]
    for o in ptd:
        o.rotation_euler = (0, 0, math.pi)
    ptd = juntar("Parafusos_Distribuicao_Frente", ptd, col=cf)
    for o in (td, ptd):
        _marcar(o)

    # --- polia (frente) e volante (trás): giram com o virabrequim --------------------------
    vb = obj(virabrequim)
    bpy.context.view_layer.update()
    vy0, vy1 = [v.y * 1000 for v in _caixa_mundo(vb)][0], [v.y * 1000 for v in _caixa_mundo(vb)][1]
    pol = [cilindro(_u("_ponta_eixo"), 40, (vy0 + 0.5) - (y0 - 17 - av), centro=(cx, ((vy0 + 0.5) + (y0 - 17 - av)) / 2, cz),
                    eixo="Y", col=cg)]
    yp = y0 - 15 - av
    pol += _anel_escalonado(cg, yp, yp - 30, (cx, cz),
                            [(150, 120, 3)] + [(150, 120, 3), (138, 120, 3)] * 4 + [(150, 120, 3)])
    pol.append(tubo(_u("_alma"), 122, 50, 8, centro=(cx, yp - 15, cz), eixo="Y", col=cg))
    pol.append(cilindro(_u("_cubo"), 60, 32, centro=(cx, yp - 16, cz), eixo="Y", col=cg))
    pol.append(_parafuso(cg, 22, 8, centro=(cx, yp - 36.5, cz), eixo="Y"))
    pol[-1].rotation_euler = (0, 0, math.pi)
    polia = juntar("Polia", pol, col=cg)
    yv = y1 + 17
    vol = [cilindro(_u("_flange_vol"), 56, yv - (vy1 - 0.5), centro=(cx, (yv + vy1 - 0.5) / 2, cz), eixo="Y", col=cg),
           cilindro(_u("_disco_vol"), 280, 22, centro=(cx, yv + 11, cz), eixo="Y", segmentos=128, col=cg),
           engrenagem(_u("_coroa"), 118, 2.5, 12, centro=(cx, yv + 11, cz), eixo="Y", col=cg)]
    for px, _py, pz in posicoes_circulo(6, 70, centro=(cx, 0, cz), plano="XZ"):
        vol.append(_parafuso(cg, 12, 6, centro=(px, yv + 22 + 3.4, pz), eixo="Y"))
    volante = juntar("Volante", vol, col=cg)
    bpy.context.view_layer.update()
    for o in (polia, volante):
        _marcar(o)
        o.parent = vb
        o.matrix_parent_inverse = vb.matrix_world.inverted()

    # --- divide o que atravessa o corte; o que está todo na frente vai para a frente -------
    for nome, col_t in list(fixas.items()):
        o = obj(nome)
        _marcar(o)
        mn, mx = _caixa_mundo(o)
        if mx.y * 1000 <= ate_y + 0.01:
            o.name = nome + "_Frente"
            mover_para_colecao(o, col_frente, dentro_de)
        elif mn.y * 1000 < ate_y - 0.01:
            dividir_frente_tras([o], ate_y, col_frente=col_frente, dentro_de=dentro_de, sobrepostas=True)
            _marcar(obj(nome + "_Frente"))
    feitas = {}
    for c in (ct, cc, cf, cg):
        feitas[c.name] = sorted(o.name for o in c.objects if o.get(_MARCA))
    return feitas


# --- materiais de render (procedurais: textura fina de fundição/usinagem, sem imagens) ----
# tipo: (cor, metálico, rugosidade, variação da rugosidade, relevo, escala do grão, verniz, cor2 ou None)
MATERIAIS_RENDER = {
    "ferro_fundido":    ((0.17, 0.17, 0.175), 0.85, 0.62, 0.12, 0.30, 900, 0.0, None),
    "aluminio_fundido": ((0.62, 0.63, 0.64), 1.0, 0.46, 0.10, 0.18, 700, 0.0, None),
    "aluminio_usinado": ((0.80, 0.81, 0.82), 1.0, 0.26, 0.06, 0.03, 300, 0.0, None),
    "aluminio_polido":  ((0.92, 0.92, 0.93), 1.0, 0.10, 0.04, 0.0, 200, 0.0, None),
    "aco_forjado":      ((0.50, 0.50, 0.52), 1.0, 0.34, 0.08, 0.06, 500, 0.0, None),
    "aco_polido":       ((0.76, 0.76, 0.77), 1.0, 0.12, 0.03, 0.0, 200, 0.0, None),
    "aco_usinado":      ((0.58, 0.58, 0.60), 1.0, 0.24, 0.06, 0.03, 300, 0.0, None),
    "aco_escuro":       ((0.10, 0.10, 0.11), 1.0, 0.32, 0.08, 0.04, 400, 0.0, None),
    "aco_zincado":      ((0.72, 0.70, 0.62), 1.0, 0.30, 0.08, 0.03, 400, 0.0, None),
    "tinta_vermelha":   ((0.50, 0.02, 0.015), 0.0, 0.32, 0.06, 0.03, 250, 1.0, None),
    "tinta_preta":      ((0.02, 0.02, 0.022), 0.0, 0.42, 0.08, 0.05, 250, 0.6, None),
    "escape":           ((0.30, 0.24, 0.19), 1.0, 0.45, 0.15, 0.12, 500, 0.0, (0.13, 0.12, 0.15)),
    "latao":            ((0.91, 0.78, 0.42), 1.0, 0.30, 0.06, 0.02, 300, 0.0, None),
    "borracha":         ((0.015, 0.015, 0.015), 0.0, 0.75, 0.08, 0.05, 600, 0.0, None),
    "junta":            ((0.05, 0.05, 0.055), 0.2, 0.55, 0.10, 0.10, 800, 0.0, None),
    "silicone_azul":    ((0.02, 0.07, 0.40), 0.0, 0.45, 0.06, 0.02, 400, 0.3, None),
    "tinta_azul":       ((0.03, 0.12, 0.45), 0.0, 0.38, 0.08, 0.04, 250, 0.6, None),
    "tinta_amarela":    ((0.85, 0.55, 0.02), 0.0, 0.40, 0.08, 0.04, 250, 0.5, None),
    "tinta_verde":      ((0.08, 0.22, 0.12), 0.0, 0.55, 0.10, 0.05, 150, 0.0, None),
    "tinta_branca":     ((0.80, 0.80, 0.78), 0.0, 0.45, 0.06, 0.02, 150, 0.0, None),
    "parede_clara":     ((0.62, 0.62, 0.58), 0.0, 0.85, 0.08, 0.15, 60, 0.0, (0.45, 0.44, 0.40)),
    "concreto":         ((0.36, 0.35, 0.33), 0.0, 0.70, 0.15, 0.25, 90, 0.0, (0.07, 0.065, 0.06)),
    "madeira_oficina":  ((0.30, 0.17, 0.08), 0.0, 0.60, 0.10, 0.10, 120, 0.0, (0.18, 0.10, 0.05)),
    "papelao":          ((0.45, 0.32, 0.18), 0.0, 0.85, 0.05, 0.10, 200, 0.0, None),
    "bloco_concreto":   ((0.58, 0.58, 0.55), 0.0, 0.88, 0.08, 0.20, 80, 0.0, None),
    "chapa_galvanizada": ((0.55, 0.56, 0.57), 1.0, 0.42, 0.12, 0.05, 150, 0.0, None),
    "tinta_cinza":      ((0.25, 0.26, 0.27), 0.0, 0.45, 0.08, 0.04, 200, 0.4, None),
    "luz_fria":         ((0.90, 0.95, 1.00), 0.0, 0.30, 0.00, 0.00, 10, 0.0, None),
    "vidro_dia":        ((0.85, 0.92, 1.00), 0.0, 0.10, 0.00, 0.00, 10, 0.0, None),
}

# extras: brilho próprio (lâmpada, janela) e tamanho das manchas (escala menor = mancha maior)
MATERIAIS_EXTRA = {
    "luz_fria": {"emissao": 6.0},
    "vidro_dia": {"emissao": 2.5},
    "concreto": {"manchas": 1.3},
    "parede_clara": {"manchas": 2.0},
    "madeira_oficina": {"manchas": 25.0},
    "bloco_concreto": {"tijolo": True},
}


def _porta(portas, identificador):
    """Entrada/saída de um nó pelo identificador interno (o nó Mix tem várias com o mesmo nome)."""
    return next(p_ for p_ in portas if p_.identifier == identificador)


def material_render(tipo, nome=None):
    """Material realista pronto (tipo = chave de MATERIAIS_RENDER). Grão em coordenadas do objeto,
    então o tamanho do grão é o mesmo em peça grande e pequena. Recria os nós se já existir."""
    cor, met, rug, var, relevo, escala, verniz, cor2 = MATERIAIS_RENDER[tipo]
    nome = nome or "R_" + tipo.title().replace("_", "_")
    mat = bpy.data.materials.get(nome) or bpy.data.materials.new(nome)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    N = nt.nodes.new
    saida = N("ShaderNodeOutputMaterial"); saida.location = (600, 0)
    bsdf = N("ShaderNodeBsdfPrincipled"); bsdf.location = (300, 0)
    nt.links.new(bsdf.outputs["BSDF"], saida.inputs["Surface"])
    coord = N("ShaderNodeTexCoord"); coord.location = (-900, 0)
    grao = N("ShaderNodeTexNoise"); grao.location = (-650, 100)
    grao.inputs["Scale"].default_value = escala
    grao.inputs["Detail"].default_value = 6.0
    grao.inputs["Roughness"].default_value = 0.6
    nt.links.new(coord.outputs["Object"], grao.inputs["Vector"])
    # rugosidade variando um pouco (metal real nunca é uniforme)
    mr = N("ShaderNodeMapRange"); mr.location = (-350, 150)
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 0.3, 0.7
    mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = max(0.02, rug - var), min(1.0, rug + var)
    nt.links.new(grao.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    # cor: leve variação (ou duas cores, no escape "queimado")
    mix = N("ShaderNodeMix"); mix.location = (-100, 250)
    mix.data_type = "RGBA"
    a_, b_ = cor, cor2 if cor2 else tuple(c * 0.8 for c in cor)
    _porta(mix.inputs, "A_Color").default_value = (*a_, 1.0)
    _porta(mix.inputs, "B_Color").default_value = (*b_, 1.0)
    if cor2:
        manchas = N("ShaderNodeTexNoise"); manchas.location = (-650, 400)
        manchas.inputs["Scale"].default_value = MATERIAIS_EXTRA.get(tipo, {}).get("manchas", 18.0)
        manchas.inputs["Detail"].default_value = 3.0
        nt.links.new(coord.outputs["Object"], manchas.inputs["Vector"])
        nt.links.new(manchas.outputs["Fac"], _porta(mix.inputs, "Factor_Float"))
    else:
        meio = N("ShaderNodeMath"); meio.location = (-350, 400)
        meio.operation = "MULTIPLY"
        meio.inputs[1].default_value = 0.5
        nt.links.new(grao.outputs["Fac"], meio.inputs[0])
        nt.links.new(meio.outputs["Value"], _porta(mix.inputs, "Factor_Float"))
    nt.links.new(_porta(mix.outputs, "Result_Color"), bsdf.inputs["Base Color"])
    bsdf.inputs["Metallic"].default_value = met
    if relevo > 0:
        bump = N("ShaderNodeBump"); bump.location = (0, -250)
        bump.inputs["Strength"].default_value = relevo
        bump.inputs["Distance"].default_value = 0.0004
        nt.links.new(grao.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    if MATERIAIS_EXTRA.get(tipo, {}).get("tijolo"):
        # parede de blocos 40 × 20 cm: (x + y, z) do objeto vira o plano do tijolo nas 4 paredes
        sep = N("ShaderNodeSeparateXYZ"); nt.links.new(coord.outputs["Object"], sep.inputs["Vector"])
        soma = N("ShaderNodeMath"); soma.operation = "ADD"
        nt.links.new(sep.outputs["X"], soma.inputs[0]); nt.links.new(sep.outputs["Y"], soma.inputs[1])
        junta = N("ShaderNodeCombineXYZ")
        nt.links.new(soma.outputs["Value"], junta.inputs["X"]); nt.links.new(sep.outputs["Z"], junta.inputs["Y"])
        tij = N("ShaderNodeTexBrick")
        nt.links.new(junta.outputs["Vector"], tij.inputs["Vector"])
        tij.inputs["Color1"].default_value = (*cor, 1.0)
        tij.inputs["Color2"].default_value = (*(c * 0.88 for c in cor), 1.0)
        tij.inputs["Mortar"].default_value = (*(c * 0.62 for c in cor), 1.0)
        tij.inputs["Scale"].default_value = 1.0
        tij.inputs["Mortar Size"].default_value = 0.012
        tij.inputs["Brick Width"].default_value = 0.4
        tij.inputs["Row Height"].default_value = 0.2
        nt.links.new(tij.outputs["Color"], bsdf.inputs["Base Color"])
        rel = N("ShaderNodeBump"); rel.inputs["Strength"].default_value = 0.5
        rel.inputs["Distance"].default_value = 0.003
        nt.links.new(tij.outputs["Fac"], rel.inputs["Height"])
        nt.links.new(rel.outputs["Normal"], bsdf.inputs["Normal"])
    brilho = MATERIAIS_EXTRA.get(tipo, {}).get("emissao", 0)
    if brilho:
        bsdf.inputs["Emission Color"].default_value = (*cor, 1.0)
        bsdf.inputs["Emission Strength"].default_value = brilho
    if verniz > 0:
        bsdf.inputs["Coat Weight"].default_value = verniz
        bsdf.inputs["Coat Roughness"].default_value = 0.06
    mat.diffuse_color = (*cor, 1.0)        # cor no modo Solid
    mat.metallic, mat.roughness = met, rug
    return mat


# nome da peça (sem "_Frente") -> tipo de material. Ordem importa: a primeira regra que bate vale.
REGRAS_MATERIAL_V8 = [
    (lambda n: n.startswith("Bloco") or n == "Nervuras_Bloco", "ferro_fundido"),
    (lambda n: n == "Selos_Bloco", "latao"),
    (lambda n: n.startswith("Cabecote"), "aluminio_fundido"),
    (lambda n: n.startswith("Tampa_Valvulas") or n == "Flanges_Tampa", "tinta_vermelha"),
    (lambda n: n == "Aletas_Tampas", "aluminio_polido"),
    (lambda n: n == "Letreiro_Tampas", "aluminio_polido"),
    (lambda n: n in ("Tampa_Oleo", "Velas"), "borracha"),
    (lambda n: n == "Juntas_Cabecote", "junta"),
    (lambda n: n.startswith("Parafusos") or n == "Bujao_Carter", "aco_zincado"),
    (lambda n: n in ("Carter", "Flange_Carter", "Nervuras_Carter"), "tinta_preta"),
    (lambda n: n in ("Coletor_Admissao", "Tampa_Distribuicao"), "aluminio_fundido"),
    (lambda n: n.startswith("Escape"), "escape"),
    (lambda n: n == "Virabrequim" or n.endswith("_Biela"), "aco_forjado"),
    (lambda n: n.endswith("_Pistao"), "aluminio_usinado"),
    (lambda n: n.endswith("_Pino"), "aco_polido"),
    (lambda n: "_Anel_" in n, "aco_escuro"),
    (lambda n: n == "Polia", "aco_escuro"),
    (lambda n: n == "Volante", "aco_usinado"),
    # periféricos, radiador e câmbio (seção 13)
    (lambda n: n in ("Distribuidor", "Motor_Arranque", "Radiador_Colmeia", "Ventoinha", "Radiador_Coifa"), "tinta_preta"),
    (lambda n: n == "Cabos_Vela", "silicone_azul"),
    (lambda n: n in ("Bomba_Agua", "Alternador", "Termostato", "Radiador_Tanques") or n.startswith("Cambio_"),
     "aluminio_fundido"),
    (lambda n: n.startswith("Polia_"), "aco_escuro"),
    (lambda n: n in ("Correia", "Mangueiras"), "borracha"),
    (lambda n: n == "Filtro_Oleo", "tinta_azul"),
    (lambda n: n == "Embreagem", "aco_usinado"),
    (lambda n: n.startswith("Sincronizador_"), "aco_polido"),
    (lambda n: n == "Garfos_Engate", "latao"),
    (lambda n: n.startswith("Eixo_"), "aco_polido"),
    (lambda n: n.startswith("Engrenagem_") or n in ("Comando_Valvulas", "Cubo_Comando"), "aco_forjado"),
    (lambda n: n == "Corrente_Distribuicao", "aco_escuro"),
    (lambda n: n.startswith("Tucho_") or n.startswith("Vareta_") or n.startswith("Valvula_"), "aco_polido"),
    (lambda n: n.startswith("Balancim_"), "aco_usinado"),
    (lambda n: n in ("Pedestais_Balancim", "Parafusos_Mancal", "Pescador_Oleo"), "aco_zincado"),
    (lambda n: n in ("Mancais_Bloco", "Capas_Mancal"), "ferro_fundido"),
    (lambda n: n == "Bomba_Oleo", "aluminio_fundido"),
    (lambda n: n == "Bicos_Injetores", "tinta_preta"),
    (lambda n: n == "Flautas_Combustivel", "tinta_vermelha"),
    (lambda n: n.startswith("Turbina_") or n.startswith("Downpipe_"), "escape"),
    (lambda n: n.startswith("Compressor_") or n.startswith("Pressurizacao_") or n.startswith("Turbo_Mancal"),
     "aluminio_polido"),
    (lambda n: n.startswith("Rotor_Compressor"), "aluminio_usinado"),
    (lambda n: n.startswith("Ponteira_"), "aco_polido"),
    (lambda n: n == "Intercooler", "tinta_preta"),
]


def materiais_v8(colecao_motor="V8"):
    """Troca o material de cada peça do V8 pelo material de render certo (pelas REGRAS_MATERIAL_V8).
    Devolve {tipo: quantidade}. Peças que nenhuma regra conhece ficam como estão."""
    cont = {}
    for o in bpy.data.collections[colecao_motor].all_objects:
        if o.type != "MESH":
            continue
        base = o.name[:-7] if o.name.endswith("_Frente") else o.name
        tipo = next((t for regra, t in REGRAS_MATERIAL_V8 if regra(base)), None)
        if tipo:
            aplicar_material(o, material_render(tipo, "R_" + tipo))
            cont[tipo] = cont.get(tipo, 0) + 1
    return cont


def acabamento_uniforme(colecao_motor="V8", angulo=30):
    """Mesmo acabamento em TODAS as peças: chanfro de 3 segmentos (largura proporcional à peça,
    0,3–1,5 mm; quem já tinha chanfro maior, como a tampa arredondada, mantém), normais
    "endurecidas" e sombreamento suave com bordas vivas acima de 'angulo'. Devolve quantas peças."""
    n = 0
    for o in bpy.data.collections[colecao_motor].all_objects:
        if o.type != "MESH":
            continue
        menor = min(d for d in o.dimensions if d > 0) * 1000
        regra = max(0.3, min(1.5, 0.012 * menor))
        antes = o.modifiers.get("Bevel")
        largura = max(regra, antes.width * 1000 if antes else 0)
        segs = max(3, antes.segments if antes else 0)
        md = bevel(o, largura, segmentos=segs, angulo=angulo)
        md.harden_normals = True
        md.use_clamp_overlap = True
        suavizar(o, angulo)
        n += 1
    return n


def estudio(alvo="V8", forca=1.0):
    """Luz de estúdio para render: 3 luzes de área (principal, preenchimento, contorno), chão escuro
    e fundo cinza, na coleção "Estudio" (fora do V8). Rodar de novo refaz. Não mexe na câmera."""
    col = colecao("Estudio")
    for o in list(col.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    objs = [o for o in bpy.data.collections[alvo].all_objects if o.type == "MESH"] if isinstance(alvo, str) else alvo
    mins, maxs = zip(*[_caixa_mundo(o) for o in objs])
    mn = Vector((min(v.x for v in mins), min(v.y for v in mins), min(v.z for v in mins)))
    mx = Vector((max(v.x for v in maxs), max(v.y for v in maxs), max(v.z for v in maxs)))
    c, t = (mn + mx) / 2, (mx - mn).length
    alvo_vazio = bpy.data.objects.new("Estudio_Alvo", None)
    col.objects.link(alvo_vazio)
    alvo_vazio.location = c
    for nome, dir_, pot, tam, cor in (("Luz_Principal", (-1.0, -1.2, 1.1), 90, 0.9, (1.0, 0.96, 0.9)),
                                     ("Luz_Preenchimento", (1.3, -0.8, 0.4), 27, 1.4, (0.9, 0.95, 1.0)),
                                     ("Luz_Contorno", (0.4, 1.4, 1.0), 80, 0.7, (1.0, 1.0, 1.0))):
        ld = bpy.data.lights.get(nome) or bpy.data.lights.new(nome, "AREA")
        ld.shape, ld.size, ld.energy, ld.color = "DISK", tam * t, pot * forca * t * t, cor
        lo = bpy.data.objects.new(nome, ld)
        col.objects.link(lo)
        lo.location = c + Vector(dir_).normalized() * t * 1.6
        tr = lo.constraints.new("TRACK_TO")
        tr.target, tr.track_axis, tr.up_axis = alvo_vazio, "TRACK_NEGATIVE_Z", "UP_Y"
    me = bpy.data.meshes.new("Estudio_Chao")
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=t * 4)
    bm.to_mesh(me); bm.free()
    chao = bpy.data.objects.new("Estudio_Chao", me)
    col.objects.link(chao)
    chao.location = (c.x, c.y, mn.z - 0.0005)
    mat_chao = material("R_Chao_Estudio", cor=(0.035, 0.035, 0.04), metalico=0.0, rugosidade=0.35)
    chao.data.materials.append(mat_chao)
    w = bpy.context.scene.world or bpy.data.worlds.new("Mundo")
    bpy.context.scene.world = w
    w.use_nodes = True
    fundo = next((n_ for n_ in w.node_tree.nodes if n_.type == "BACKGROUND"), None)
    if fundo is not None:
        fundo.inputs["Color"].default_value = (0.045, 0.047, 0.052, 1.0)
        fundo.inputs["Strength"].default_value = 1.0
    return col


def acabamento_render_v8(estudio_luz=True, conferir=True, salvar_arquivo=True, **medidas):
    """
    Tudo de uma vez no V8 já montado (receitas 7 + 8): detalhes e peças novas, materiais de render,
    acabamento uniforme, luz de estúdio, conferência de encostos e salvamento.
    Pode rodar de novo: refaz os detalhes sem duplicar.
    """
    import time
    t0 = time.time()
    feitas = detalhes_v8(**medidas)
    for c, nomes in feitas.items():
        print(f"[detalhes] V8/{c}: {len(nomes)} → {', '.join(nomes)}")
    print("[materiais]", materiais_v8())
    print("[acabamento] peças com chanfro + suave:", acabamento_uniforme())
    if estudio_luz:
        estudio()
        print("[estudio] 3 luzes + chão + fundo")
    if conferir:
        moveis = [o for nome in ("Virabrequim", "Pistoes", "Aneis", "Pinos", "Bielas")
                  if nome in bpy.data.collections for o in bpy.data.collections[nome].all_objects]
        fixos = [o for o in bpy.data.collections["V8"].all_objects if o.type == "MESH" and o not in moveis]
        cena = bpy.context.scene
        encostos(moveis, fixos, quadros=list(range(cena.frame_start, cena.frame_end + 1, 4)))
    dg = bpy.context.evaluated_depsgraph_get()
    tri = 0
    for o in bpy.data.collections["V8"].all_objects:
        if o.type == "MESH":
            me = o.evaluated_get(dg).to_mesh()
            me.calc_loop_triangles()
            tri += len(me.loop_triangles)
            o.evaluated_get(dg).to_mesh_clear()
    print(f"[total] V8 com {tri:,} triângulos".replace(",", "."))
    if salvar_arquivo and bpy.data.filepath:
        salvar()
        print("salvo")
    print(f"[tempo] {time.time() - t0:.1f} s")


# ============================================================
# 13. PERIFÉRICOS, RADIADOR, CÂMBIO E OFICINA (V8 das receitas 7–9)
# ============================================================
# Peças que giram (polias, ventoinha, engrenagens, embreagem) seguem o virabrequim por DRIVER:
# rotação Y = rotação Y do virabrequim × razão. Funciona em qualquer quadro e no render.

def girar_com(alvo, razao, motor="Virabrequim", eixo="Y"):
    """Faz 'alvo' girar em Y junto com 'motor' (driver): giro = giro_do_motor × razao.
    Razão negativa = sentido contrário (engrenagem engrenada). A origem do alvo tem que estar no eixo."""
    o = obj(alvo) if isinstance(alvo, str) else alvo
    o.rotation_mode = "XYZ"
    ind = "XYZ".index(eixo.upper())
    try:
        o.driver_remove("rotation_euler", ind)
    except TypeError:
        pass
    fc = o.driver_add("rotation_euler", ind)
    drv = fc.driver
    drv.type = "SCRIPTED"
    v = drv.variables.new()
    v.name, v.type = "giro", "SINGLE_PROP"
    v.targets[0].id_type = "OBJECT"
    v.targets[0].id = obj(motor)
    v.targets[0].data_path = "rotation_euler[1]"
    drv.expression = f"giro*{razao:.6f}"
    return o


def _no_eixo(o, ponto_mm):
    """Origem no eixo de giro (para girar no lugar certo)."""
    return origem_em(o, ponto_mm)


def _polia(nome, col, centro_xz, y_ini, largura, diametro, furos=4):
    """Polia com canais e furos (os furos mostram que ela está girando)."""
    cx, cz = centro_xz
    pecas = _anel_escalonado(col, y_ini, y_ini - largura, (cx, cz),
                             [(diametro, diametro - 22, 3)] +
                             [(diametro, diametro - 22, 2.5), (diametro - 8, diametro - 22, 2.5)] * int((largura - 6) / 5) +
                             [(diametro, diametro - 22, 3)])
    alma = tubo(_u("_alma"), diametro - 20, 22, 6, centro=(cx, y_ini - largura / 2, cz), eixo="Y", col=col)
    for px, _py, pz in posicoes_circulo(furos, diametro * 0.5, centro=(cx, 0, cz), plano="XZ"):
        furo(alma, diametro * 0.16, 10, (px, y_ini - largura / 2, pz), eixo="Y")
    pecas += [alma, cilindro(_u("_cubo"), 30, largura, centro=(cx, y_ini - largura / 2, cz), eixo="Y", col=col)]
    p_ = juntar(nome, pecas, col=col)
    return _no_eixo(p_, (cx, y_ini - largura / 2, cz))


def _engrenagem_em_fase(nome, col, dentes, modulo, largura, centro, dente_para_baixo):
    """Engrenagem no eixo Y com a fase acertada para engrenar com a vizinha de baixo/de cima:
    dente_para_baixo=True põe um DENTE apontando para -Z; False põe um VÃO apontando para +Z."""
    g = engrenagem(nome, dentes, modulo, largura, centro=(0, 0, 0), eixo="Y", col=col)
    passo = 360.0 / dentes
    delta = (90.0 - 0.41 * passo) if dente_para_baixo else (-90.0 - 0.91 * passo)
    g.data.transform(Matrix.Rotation(math.radians(delta), 4, "Y"))
    g.location = _vec_mm(centro)
    return g


def perifericos_v8(col="Perifericos", dentro_de="V8", ys_a=(11, 111, 211, 311), ys_b=(35, 135, 235, 335),
                   centro=(0, 0, 150), angulo_banco=45, diametro=86, parede=9, deck=222, altura_cabecote=55,
                   raio_carcaca=95, virabrequim="Virabrequim"):
    """
    Peças que faltavam em volta do V8 (medidas das receitas 7–9):
      • DISTRIBUIDOR atrás do coletor + 8 CABOS DE VELA (das velas até a tampa do distribuidor);
      • CORREIA ligando polia do virabrequim, BOMBA D'ÁGUA e ALTERNADOR (as polias giram);
      • MOTOR DE ARRANQUE (lado A, junto do sino do câmbio) e FILTRO DE ÓLEO (lado B).
    Rodar de novo apaga e refaz. Devolve os nomes criados.
    """
    for o in [o for o in bpy.data.objects if o.get(_MARCA + "_perif")]:
        apagar(o)
    cp = colecao(col, dentro_de)
    cx, cy, cz = centro
    y0, y1 = _extensao_y(ys_a, ys_b, diametro, parede)
    largura = diametro + 2 * parede + 6
    s_cab = deck + altura_cabecote
    feitas = []

    def marca(o):
        o[_MARCA + "_perif"] = True
        feitas.append(o.name)
        return o

    # --- distribuidor (atrás do coletor, no meio do V) -------------------------------------
    yd, z_base, z_tampa = 392, cz + 206, cz + 248     # acima dos tuchos de trás e da flange do sino
    d_ = [cilindro(_u("_dist"), 56, z_tampa - z_base, centro=(cx, yd, (z_base + z_tampa) / 2), col=cp),
          cilindro(_u("_dist_pescoco"), 30, z_base - (cz + 148), centro=(cx, yd - 5, (z_base + cz + 148) / 2), col=cp),
          cilindro(_u("_dist_tampa"), 80, 30, centro=(cx, yd, z_tampa + 15), segmentos=48, col=cp),
          cilindro(_u("_dist_centro"), 12, 20, centro=(cx, yd, z_tampa + 40), segmentos=16, col=cp)]
    torres = posicoes_circulo(8, 58, centro=(cx, yd, z_tampa + 37), plano="XY", angulo_inicial=22.5)
    for tx, ty, tz in torres:
        d_.append(cilindro(_u("_torre"), 11, 14, centro=(tx, ty, tz), segmentos=16, col=cp))
    marca(juntar("Distribuidor", d_, col=cp))

    # --- cabos de vela: da ponta de cada cachimbo até uma torre do distribuidor -------------
    cabos = []
    for _, ang, ys in (("A", -angulo_banco, ys_a), ("B", angulo_banco, ys_b)):
        fora = -1 if ang < 0 else 1
        # cada fileira usa as 4 torres do seu lado do distribuidor, da frente para trás
        minhas = sorted([t_ for t_ in torres if t_[0] * fora > 0], key=lambda t_: t_[1])
        for i, (yv, (tx, ty, tz)) in enumerate(zip(ys, minhas)):
            # cabo sai da vela, sobe pelo lado de fora da tampa e corre junto com os outros até o fundo
            lado = fora * (largura / 2 + 26 + 8 * i)
            s_feixe = s_cab + 28 + 6 * i
            p0 = _ponto_banco(ang, yv + 34, s_cab - 15, fora * (largura / 2 + 18 + 26), centro)
            p1 = _ponto_banco(ang, yv + 34, s_feixe, lado, centro)
            p2 = _ponto_banco(ang, 330 + 6 * i, s_feixe, lado, centro)
            p2b = _ponto_banco(ang, 345 + 6 * i, s_feixe + 75, fora * 8 * i, centro)    # passa POR CIMA da tampa
            p3 = (fora * (60 + 8 * i), ty - 25, tz + 35 + 5 * i)
            cabos.append(tubo_curvo(_u("_cabo"), [tuple(p0), tuple(p1), tuple(p2), tuple(p2b), p3, (tx, ty, tz + 18),
                                                  (tx, ty, tz + 4)], 7, col=cp, resolucao=16))
    marca(juntar("Cabos_Vela", cabos, col=cp))

    # --- frente: polia da bomba d'água, alternador, correia ---------------------------------
    av = AVANCO_FRENTE
    y_corr, larg_corr = -68 - av, 22                # plano da correia (atrás dela fica a corrente de distribuição)
    c_vira, r_vira = (cx, cz), 75
    c_bomba, r_bomba = (cx, cz + 130), 50
    c_alt, r_alt = (cx - 175, cz - 40), 35
    caixa_bomba = caixa(_u("_caixa_bomba"), 120, 12, 70, centro=(cx, y0 - 5 - av, cz + 115), col=cp)
    bico = cilindro(_u("_bico_bomba"), 32, 30, centro=(cx + 70, y0 - 13 - av, cz + 105), eixo="X", col=cp)
    marca(juntar("Bomba_Agua", [caixa_bomba, bico], col=cp))
    pb = marca(_polia("Polia_Bomba", cp, c_bomba, y_corr, larg_corr, 2 * r_bomba))
    girar_com(pb, r_vira / r_bomba, virabrequim)
    alt = [cilindro(_u("_alt"), 110, 104, centro=(c_alt[0], -22, c_alt[1]), eixo="Y", segmentos=48, col=cp),
           cilindro(_u("_alt_frente"), 96, 6, centro=(c_alt[0], -63 - av, c_alt[1]), eixo="Y", segmentos=48, col=cp),
           caixa(_u("_alt_suporte"), 30, 40, 40, centro=(c_alt[0] + 68, -20, c_alt[1]), col=cp)]
    for k in range(10):                                    # aletas de ventilação em volta
        a_ = 2 * math.pi * k / 10
        alt.append(caixa(_u("_alt_aleta"), 4, 80, 10, centro=(c_alt[0] + 57 * math.cos(a_), -15,
                                                              c_alt[1] + 57 * math.sin(a_)), col=cp))
    marca(juntar("Alternador", alt, col=cp))
    pa = marca(_polia("Polia_Alternador", cp, c_alt, y_corr, larg_corr, 2 * r_alt, furos=3))
    girar_com(pa, r_vira / r_alt, virabrequim)
    circ = [(c_vira, r_vira), (c_bomba, r_bomba), (c_alt, r_alt)]
    fora_ = perfil_extrudado(_u("_correia"), _envoltoria_circulos([(c, r + 4) for c, r in circ], 64),
                             larg_corr, centro=(0, y_corr - larg_corr / 2, 0), plano="XZ", col=cp)
    dentro_ = perfil_extrudado(_u("_correia_in"), _envoltoria_circulos([(c, r + 0.3) for c, r in circ], 64),
                               larg_corr + 2, centro=(0, y_corr - larg_corr / 2, 0), plano="XZ", col=cp)
    boolean(fora_, dentro_)
    fora_.name = "Correia"
    marca(fora_)

    # --- motor de arranque (lado A, embaixo, junto do volante) ------------------------------
    xa, za = cx - 155, cz - 127
    arr = [cilindro(_u("_arr"), 90, 150, centro=(xa, y1 + 130, za), eixo="Y", segmentos=48, col=cp),
           cilindro(_u("_arr_bico"), 40, 35, centro=(xa, y1 + 42, za), eixo="Y", col=cp),
           cilindro(_u("_arr_sol"), 50, 110, centro=(xa - 30, y1 + 125, za + 58), eixo="Y", col=cp)]
    marca(juntar("Motor_Arranque", arr, col=cp))

    # --- filtro de óleo (lado B, deitado) -----------------------------------------------------
    xb, yf, zf = raio_carcaca + parede, 115, cz - 55              # face lateral do bloco (x = 104)
    fil = [cilindro(_u("_filtro_base"), 76, 10, centro=(xb + 5, yf, zf), eixo="X", col=cp),
           cilindro(_u("_filtro"), 76, 95, centro=(xb + 10 + 47.5, yf, zf), eixo="X", segmentos=48, col=cp)]
    for k in range(3):
        fil.append(torus(_u("_filtro_friso"), 77, 3, centro=(xb + 31 + 22 * k, yf, zf), eixo="X",
                         segmentos=48, segmentos_tubo=8, col=cp))
    marca(juntar("Filtro_Oleo", fil, col=cp))
    return feitas


def radiador_v8(col="Radiador", dentro_de="V8", centro=(0, 0, 150), virabrequim="Virabrequim", y_radiador=-250):
    """Radiador na frente, mangueiras até a bomba d'água e o termostato, e VENTOINHA girando com a bomba."""
    for o in [o for o in bpy.data.objects if o.get(_MARCA + "_rad")]:
        apagar(o)
    cr = colecao(col, dentro_de)
    cx, cy, cz = centro
    feitas = []

    def marca(o):
        o[_MARCA + "_rad"] = True
        feitas.append(o.name)
        return o

    yr = y_radiador                                    # meio do radiador (30 mm de espessura)
    nucleo = [caixa(_u("_nucleo"), 500, 30, 360, centro=(cx, yr, cz + 110), col=cr)]
    for k in range(51):                                # aletas verticais do colmeia
        nucleo.append(caixa(_u("_aleta_rad"), 1.2, 32, 358, centro=(cx - 250 + 10 * k, yr, cz + 110), col=cr))
    marca(juntar("Radiador_Colmeia", nucleo, col=cr))
    tanques = [cilindro(_u("_tanque_cima"), 50, 520, centro=(cx, yr, cz + 312), eixo="X", segmentos=40, col=cr),
               cilindro(_u("_tanque_baixo"), 50, 520, centro=(cx, yr, cz - 92), eixo="X", segmentos=40, col=cr),
               esfera(_u("_tampo_tq"), 50, centro=(cx - 260, yr, cz + 312), segmentos=32, aneis=16, col=cr),
               esfera(_u("_tampo_tq"), 50, centro=(cx + 260, yr, cz + 312), segmentos=32, aneis=16, col=cr),
               esfera(_u("_tampo_tq"), 50, centro=(cx - 260, yr, cz - 92), segmentos=32, aneis=16, col=cr),
               esfera(_u("_tampo_tq"), 50, centro=(cx + 260, yr, cz - 92), segmentos=32, aneis=16, col=cr),
               caixa(_u("_suporte_rad"), 60, 50, 30, centro=(cx - 240, yr, cz - 120), col=cr),
               caixa(_u("_suporte_rad"), 60, 50, 30, centro=(cx + 240, yr, cz - 120), col=cr),
               cilindro(_u("_gargalo"), 30, 20, centro=(cx + 160, yr, cz + 335), segmentos=24, col=cr),
               caixa(_u("_lateral"), 20, 36, 360, centro=(cx - 260, yr, cz + 110), col=cr),
               caixa(_u("_lateral"), 20, 36, 360, centro=(cx + 260, yr, cz + 110), col=cr),
               cilindro(_u("_tampa_rad"), 42, 16, centro=(cx + 160, yr, cz + 342), segmentos=32, col=cr),
               cilindro(_u("_bocal_cima"), 36, 34, centro=(cx - 150, yr + 35, cz + 310), eixo="Y", col=cr),
               cilindro(_u("_bocal_baixo"), 36, 34, centro=(cx + 150, yr + 35, cz - 90), eixo="Y", col=cr)]
    marca(juntar("Radiador_Tanques", tanques, col=cr))
    # defletor (coifa) em volta da ventoinha, do radiador até perto das pás
    av = AVANCO_FRENTE
    coifa = tubo(_u("_coifa"), 344, 332, (-108 - av) - (yr + 15), centro=(cx, ((yr + 15) + (-108 - av)) / 2, cz + 130), eixo="Y",
                 segmentos=96, col=cr)
    placa = caixa(_u("_placa_coifa"), 500, 4, 380, centro=(cx, yr + 17, cz + 110), col=cr)
    boolean(placa, cilindro(_u("_furo_coifa"), 334, 20, centro=(cx, yr + 17, cz + 130), eixo="Y", segmentos=96, col=cr))
    marca(juntar("Radiador_Coifa", [coifa, placa], col=cr))
    # termostato em cima da borboleta + mangueiras
    marca(juntar("Termostato", [cilindro(_u("_termo"), 40, 34, centro=(cx, -13, cz + 255), eixo="Y", col=cr),
                                cilindro(_u("_termo_bico"), 30, 30, centro=(cx, -40, cz + 262), eixo="Y", col=cr)],
                 col=cr))
    m1 = tubo_curvo(_u("_mang"), [(cx, -45, cz + 262), (cx - 30, -75, cz + 300), (cx - 150, yr + 48, cz + 310),
                                   (cx - 150, yr + 32, cz + 310)], 36, col=cr)
    m2 = tubo_curvo(_u("_mang"), [(cx + 150, yr + 32, cz - 90), (cx + 150, yr + 70, cz - 45), (cx + 120, -70, cz + 60),
                                   (cx + 85, -62 - av, cz + 105), (cx + 75, -62 - av, cz + 105)], 36, col=cr)
    marca(juntar("Mangueiras", [m1, m2], col=cr))
    # ventoinha na frente da polia da bomba (gira junto com ela)
    c_v = (cx, cz + 130)
    yv = -125 - av
    pas = [cilindro(_u("_cubo_vent"), 80, 14, centro=(c_v[0], yv, c_v[1]), eixo="Y", col=cr),
           cilindro(_u("_espacador"), 50, 34, centro=(c_v[0], yv + 22, c_v[1]), eixo="Y", col=cr)]
    for k in range(7):
        a_ = 360.0 * k / 7
        pa_ = caixa(_u("_pa"), 100, 3, 56, centro=(0, 0, 0), col=cr)
        pa_.data.transform(Matrix.Rotation(math.radians(25), 4, "X"))          # torção da pá
        pa_.data.transform(Matrix.Translation(_vec_mm((98, 0, 0))))
        pa_.data.transform(Matrix.Rotation(math.radians(a_), 4, "Y"))
        pa_.location = _vec_mm((c_v[0], yv, c_v[1]))
        pas.append(pa_)
    v = marca(juntar("Ventoinha", pas, col=cr))
    _no_eixo(v, (c_v[0], yv, c_v[1]))
    girar_com(v, 75 / 50, virabrequim)
    return feitas


def _cone_oco(nome, r1_ext, r2_ext, r1_int, r2_int, y_a, y_b, centro_xz, col, segmentos=96):
    """Tronco de cone OCO ao longo de Y (sino, rabeta): raios externos/internos no começo (y_a) e no fim (y_b)."""
    cx, cz = centro_xz
    bm = bmesh.new()
    an = []
    for r_e, r_i, y in ((r1_ext, r1_int, y_a), (r2_ext, r2_int, y_b)):
        ext, int_ = [], []
        for k in range(segmentos):
            a_ = 2 * math.pi * k / segmentos
            ext.append(bm.verts.new((mm(cx + r_e * math.cos(a_)), mm(y), mm(cz + r_e * math.sin(a_)))))
            int_.append(bm.verts.new((mm(cx + r_i * math.cos(a_)), mm(y), mm(cz + r_i * math.sin(a_)))))
        an.append((ext, int_))
    (e0, i0), (e1, i1) = an
    for k in range(segmentos):
        j = (k + 1) % segmentos
        bm.faces.new((e0[k], e0[j], e1[j], e1[k]))
        bm.faces.new((i0[j], i0[k], i1[k], i1[j]))
        bm.faces.new((e0[j], e0[k], i0[k], i0[j]))
        bm.faces.new((e1[k], e1[j], i1[j], i1[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _objeto_de_bmesh(nome, bm, col)


def cambio_v8(col="Transmissao", col_tampa="Carcaca_Frente", dentro_de="V8", centro=(0, 0, 150), y_inicio=404,
              virabrequim="Virabrequim"):
    """
    Câmbio manual de 5 marchas atrás do volante: SINO (com embreagem dentro), CAIXA com eixo primário,
    eixo secundário e 5 pares de engrenagens GIRANDO (fase certa, sem dente atravessar), rabeta e flange.
    Sino e caixa são cortados no meio (z do eixo): a metade de CIMA vai para 'col_tampa' — esconder essa
    coleção mostra embreagem e engrenagens, igual ao corte do motor.
    """
    for o in [o for o in bpy.data.objects if o.get(_MARCA + "_cambio")]:
        apagar(o)
    ct = colecao(col, dentro_de)
    cf = colecao(col_tampa, dentro_de)
    cx, cy, cz = centro
    feitas = []

    def marca(o):
        o[_MARCA + "_cambio"] = True
        feitas.append(o.name)
        return o

    z_sec = cz - 85                                   # eixo secundário (85 mm abaixo)
    y_sino1 = y_inicio + 116                          # sino: flange + cilindro + cone até a caixa
    y_cx0, y_cx1, y_rab1 = y_sino1, y_sino1 + 220, y_sino1 + 340
    # --- SINO: flange parafusada no bloco, parte reta em volta do volante, cone até a caixa ---------
    sino = [tubo(_u("_flange_sino"), 404, 344, 10, centro=(cx, y_inicio + 5, cz), eixo="Y", segmentos=96, col=ct),
            tubo(_u("_sino_reto"), 370, 344, 50, centro=(cx, y_inicio + 35, cz), eixo="Y", segmentos=96, col=ct),
            _cone_oco(_u("_sino_cone"), 185, 112, 172, 100, y_inicio + 60, y_sino1, (cx, cz), ct),
            tubo(_u("_parede_sino"), 230, 40, 8, centro=(cx, y_sino1 - 4, cz), eixo="Y", segmentos=64, col=ct)]
    for k in range(8):                                # nervuras do sino
        a_ = math.radians(22.5 + 45 * k)
        nv = caixa(_u("_nerv_sino"), 6, 56, 14, col=ct)
        nv.rotation_euler = (0, a_, 0)
        nv.location = _vec_mm((cx + 188 * math.sin(a_), y_inicio + 40, cz + 188 * math.cos(a_)))
        sino.append(nv)
    for px, _py, pz in posicoes_circulo(12, 384, centro=(cx, 0, cz), plano="XZ", angulo_inicial=15):
        sino.append(_parafuso(ct, 12, 6, centro=(px, y_inicio + 10 + 3.4, pz), eixo="Y"))
    sino.append(cilindro(_u("_aloj_arranque"), 84, 40, centro=(cx - 155, y_inicio + 20, cz - 127), eixo="Y", col=ct))
    sino = juntar("Cambio_Sino", sino, col=ct)
    # --- CAIXA: casca em volta dos dois eixos, com nervuras, tampa lateral, torre de engate ---------
    def casca(r_ext, y_a, y_b, nome_):
        c_ = perfil_extrudado(nome_, _envoltoria_circulos([((cx, cz), r_ext), ((cx, z_sec), r_ext + 4)], 64), y_b - y_a,
                              centro=(0, (y_a + y_b) / 2, 0), plano="XZ", col=ct)
        return c_
    ym_c = y_cx0 + 130
    pecas = [casca(80, y_cx0, ym_c, _u("_casca1")), casca(76, ym_c - 0.5, y_cx1, _u("_casca2"))]
    for yk in (y_cx0 + 30, y_cx0 + 70, y_cx0 + 110, y_cx0 + 160, y_cx0 + 200):
        pecas.append(casca(84 if yk < ym_c else 80, yk - 3, yk + 3, _u("_nerv_cx")))
    for sx in (-1, 1):                                # nervuras compridas nas laterais
        pecas.append(caixa(_u("_nerv_long"), 8, 200, 10, centro=(cx + sx * 84, (y_cx0 + y_cx1) / 2, cz - 40), col=ct))
    pecas.append(caixa(_u("_tampa_lat"), 8, 150, 96, centro=(cx + 86, y_cx0 + 110, cz - 50), col=ct))
    for dy in (-60, 0, 60):
        for dz in (-38, 38):
            pf = _parafuso(ct, 9, 5, centro=(cx + 90 + 2.9, y_cx0 + 110 + dy, cz - 50 + dz), eixo="X")
            pecas.append(pf)
    pecas.append(_parafuso(ct, 17, 7, centro=(cx, y_cx0 + 150, z_sec - 84 - 3.9), eixo="Z"))       # bujão
    pecas[-1].rotation_euler = (math.pi, 0, 0)
    pecas.append(_parafuso(ct, 17, 7, centro=(cx - 84 - 3.9, y_cx0 + 170, cz - 20), eixo="X"))     # abastecimento
    pecas[-1].rotation_euler = (0, 0, math.pi)
    # torre de engate + coifa sanfonada + alavanca
    yt = y_cx0 + 95
    pecas += [caixa(_u("_torre"), 90, 120, 36, centro=(cx, yt, cz + 82), col=ct),
              cilindro(_u("_base_coifa"), 86, 8, centro=(cx, yt, cz + 104), segmentos=48, col=ct)]
    for k in range(6):
        pecas.append(torus(_u("_coifa_g"), 72 - 7 * k, 9, centro=(cx, yt, cz + 114 + 9 * k), segmentos=40,
                           segmentos_tubo=10, col=ct))
    pecas += [cilindro(_u("_alavanca"), 14, 200, centro=(cx, yt, cz + 250), col=ct),
              esfera(_u("_manopla"), 46, centro=(cx, yt, cz + 360), col=ct)]
    # interruptor de ré com chicote até o sino
    pecas.append(cilindro(_u("_int_re"), 20, 26, centro=(cx - 82 - 13, y_cx0 + 60, cz + 20), eixo="X", col=ct))
    pecas.append(tubo_curvo(_u("_chicote"), [(cx - 108, y_cx0 + 60, cz + 20), (cx - 120, y_cx0 + 20, cz + 60),
                                             (cx - 150, y_inicio + 70, cz + 120), (cx - 170, y_inicio + 30, cz + 150)],
                            7, col=ct))
    caixa_c = _resolver("Cambio_Caixa", pecas, [casca(66, y_cx0 + 8, y_cx1 - 8, _u("_oco1"))], ct)
    rab = juntar("Cambio_Rabeta", [_cone_oco(_u("_rabeta"), 60, 46, 20, 18, y_cx1, y_rab1, (cx, cz), ct),
                                   cilindro(_u("_flange_saida"), 110, 12, centro=(cx, y_rab1 + 6, cz), eixo="Y", col=ct)]
                 + [_parafuso(ct, 10, 5, centro=(px, y_rab1 + 12 + 2.9, pz), eixo="Y")
                    for px, _py, pz in posicoes_circulo(4, 80, centro=(cx, 0, cz), plano="XZ", angulo_inicial=45)]
                 + [caixa(_u("_coxim"), 70, 50, 30, centro=(cx, y_cx1 + 60, cz - 62), col=ct)], col=ct)
    marca(rab)
    # corta sino e caixa no plano do eixo: metade de cima vira a "tampa" (vai para col_tampa)
    for peca in (sino, caixa_c):
        mn, mx = _caixa_mundo(peca)
        tampa_cx = caixa(_u("_corte_cambio"), (mx.x - mn.x) * 1000 + 40, (mx.y - mn.y) * 1000 + 40,
                         (mx.z * 1000 - cz) + 20, centro=(cx, (mn.y + mx.y) * 500, (mx.z * 1000 + cz) / 2 + 10), col=ct)
        cima = peca.copy()
        cima.data = peca.data.copy()
        cima.name = peca.name + "_Frente"
        cf.objects.link(cima)
        for alvo, op in ((cima, "INTERSECT"), (peca, "DIFFERENCE")):
            md = alvo.modifiers.new("_Divide", "BOOLEAN")
            md.operation, md.solver, md.object = op, "EXACT", tampa_cx
            md.use_self = md.use_hole_tolerant = True
            _aplicar_so(alvo, md)
        apagar(tampa_cx)
        marca(peca)
        marca(cima)
    # embreagem (presa ao virabrequim: gira junto)
    vb = obj(virabrequim)
    emb = [cilindro(_u("_platô"), 270, 20, centro=(cx, 452, cz), eixo="Y", segmentos=96, col=ct),
           cilindro(_u("_disco_emb"), 230, 8, centro=(cx, 446, cz), eixo="Y", segmentos=96, col=ct)]
    for px, _py, pz in posicoes_circulo(6, 240, centro=(cx, 0, cz), plano="XZ"):
        emb.append(_parafuso(ct, 10, 5, centro=(px, 462 + 3, pz), eixo="Y"))
    for k in range(12):                               # molas diafragma
        a_ = 2 * math.pi * k / 12
        emb.append(caixa(_u("_mola"), 14, 4, 60, centro=(cx + 70 * math.cos(a_), 463, cz + 70 * math.sin(a_)), col=ct))
    emb.append(cilindro(_u("_primario_in"), 30, y_cx0 - 2 - 440, centro=(cx, (440 + y_cx0 - 2) / 2, cz), eixo="Y",
                        col=ct))
    emb = marca(juntar("Embreagem", emb, col=ct))
    _no_eixo(emb, (cx, 452, cz))
    bpy.context.view_layer.update()
    emb.parent = vb
    emb.matrix_parent_inverse = vb.matrix_world.inverted()
    # eixos e engrenagens (5 pares, soma dos dentes = 68 → distância entre eixos 85 mm com módulo 2,5)
    pares = [(20, 48), (28, 40), (34, 34), (40, 28), (44, 24)]
    girar_com(marca(cilindro("Eixo_Principal", 30, y_cx1 - y_cx0 - 20, centro=(cx, (y_cx0 + y_cx1) / 2, cz), eixo="Y",
                             col=ct)), 1.0, virabrequim)
    sec = marca(cilindro("Eixo_Secundario", 28, y_cx1 - y_cx0 - 20, centro=(cx, (y_cx0 + y_cx1) / 2, z_sec), eixo="Y",
                         col=ct))
    n_in, n_c1 = pares[0]
    giro_sec = -n_in / n_c1
    girar_com(sec, giro_sec, virabrequim)
    for k, (nm, nc) in enumerate(pares):
        yk = y_cx0 + 32 + k * 40
        gm = marca(_engrenagem_em_fase(f"Engrenagem_{k + 1}_Principal", ct, nm, 2.5, 18, (cx, yk, cz), True))
        gc = marca(_engrenagem_em_fase(f"Engrenagem_{k + 1}_Secundaria", ct, nc, 2.5, 18, (cx, yk, z_sec), False))
        girar_com(gc, giro_sec, virabrequim)
        girar_com(gm, 1.0 if k == 0 else -giro_sec * nc / nm, virabrequim)
    # sincronizadores (luvas) entre os pares e garfos de engate na haste (por cima)
    garfos = [cilindro(_u("_haste_garfo"), 12, y_cx1 - y_cx0 - 20, centro=(cx + 44, (y_cx0 + y_cx1) / 2, cz + 50),
                       eixo="Y", segmentos=16, col=ct)]
    for k, ys_ in enumerate((y_cx0 + 52, y_cx0 + 132)):
        luva = marca(tubo(f"Sincronizador_{k + 1}", 70, 32, 12, centro=(cx, ys_, cz), eixo="Y", segmentos=48, col=ct))
        boolean(luva, torus(_u("_canal_luva"), 70, 6, centro=(cx, ys_, cz), eixo="Y", segmentos=48, segmentos_tubo=8,
                            col=ct))
        girar_com(luva, 1.0, virabrequim)
        g_ = tubo(_u("_garfo"), 92, 78, 6, centro=(cx, ys_, cz), eixo="Y", segmentos=48, col=ct)
        boolean(g_, caixa(_u("_meio_garfo"), 200, 20, 100, centro=(cx, ys_, cz - 50 - 8), col=ct))
        garfos += [g_, caixa(_u("_braco_garfo"), 10, 6, 26, centro=(cx + 42, ys_, cz + 38), col=ct)]
    marca(juntar("Garfos_Engate", garfos, col=ct))
    return feitas


def turbos_v8(col="Turbos", dentro_de="V8", centro=(0, 0, 150), virabrequim="Virabrequim", razao_rotor=12.0,
              x_turbo=300, z_turbo=190, y_compressor=-125, y_turbina=-35):
    """
    BITURBO estilo Banks: um turbo em cada lateral da FRENTE, colado no motor, eixo apontando para a
    frente. Compressor na frente com o ROTOR à mostra na boca (gira 'razao_rotor' × o virabrequim),
    turbina atrás dele recebendo o coletor (rode detalhes_v8(turbo=True) antes). Tubos de pressurização
    sobem até o INTERCOOLER em cima do coletor de admissão; downpipes voltam por baixo até ponteiras
    cromadas atrás. As pontas ficam em obj["ponta_escape"] (mm) para a fumaça. Rodar de novo refaz.
    """
    for o in [o for o in bpy.data.objects if o.get(_MARCA + "_turbo")]:
        apagar(o)
    ct = colecao(col, dentro_de)
    cx, cy, cz = centro
    feitas = []

    def marca(o):
        o[_MARCA + "_turbo"] = True
        feitas.append(o.name)
        return o

    for letra, s in (("A", -1), ("B", 1)):
        xt, zt = s * x_turbo, z_turbo
        yc, yt = y_compressor, y_turbina
        quente = [cilindro(_u("_turbina"), 110, 50, centro=(xt, yt, zt), eixo="Y", segmentos=48, col=ct),
                  torus(_u("_caracol_t"), 112, 44, centro=(xt, yt, zt), eixo="Y", segmentos=48, segmentos_tubo=16,
                        col=ct),
                  # saída no centro, para trás (como num turbo de verdade)
                  cilindro(_u("_saida_t"), 66, 22, centro=(xt, yt + 36, zt), eixo="Y", segmentos=48, col=ct),
                  # entrada por baixo do caracol: bocal + flange parafusada onde o coletor chega
                  cilindro(_u("_entrada_t"), 56, 28, centro=(s * 290, yt, zt - 84), eixo="X", segmentos=40, col=ct),
                  caixa(_u("_flange_t"), 8, 74, 74, centro=(s * 276, yt, zt - 90), col=ct)]
        for dy, dz in ((-26, -26), (26, -26), (-26, 26), (26, 26)):
            pf = _parafuso(ct, 10, 5, centro=(s * (272 - 2.9), yt + dy, zt - 90 + dz), eixo="X")
            if s > 0:
                pf.data.transform(Matrix.Rotation(math.pi, 4, "Z"))      # cabeça virada para o lado do coletor
            quente.append(pf)
        marca(juntar(f"Turbina_{letra}", quente, col=ct))
        marca(juntar(f"Turbo_Mancal_{letra}", [cilindro(_u("_mancal"), 64, (yt - 25) - (yc + 25),
                                                        centro=(xt, (yt - 25 + yc + 25) / 2, zt), eixo="Y", col=ct)],
                     col=ct))
        frio = [tubo(_u("_compressor"), 140, 72, 50, centro=(xt, yc, zt), eixo="Y", segmentos=64, col=ct),
                torus(_u("_caracol_c"), 140, 40, centro=(xt, yc + 5, zt), eixo="Y", segmentos=48, segmentos_tubo=16,
                      col=ct),
                tubo(_u("_boca_c"), 82, 68, 40, centro=(xt, yc - 45, zt), eixo="Y", col=ct),
                torus(_u("_bocal"), 84, 10, centro=(xt, yc - 66, zt), eixo="Y", segmentos=48, segmentos_tubo=10,
                      col=ct),
                cilindro(_u("_saida_c"), 54, 50, centro=(xt, yc, zt + 90), segmentos=32, col=ct)]
        marca(juntar(f"Compressor_{letra}", frio, col=ct))
        # rotor à mostra na boca do compressor: cubo + 8 pás torcidas, girando em Y
        pas = [cilindro(_u("_cubo_rotor"), 24, 36, centro=(0, 0, 0), eixo="Y", col=ct)]
        for k in range(8):
            pa_ = caixa(_u("_pa_rotor"), 2.2, 30, 25, centro=(0, 0, 0), col=ct)
            pa_.data.transform(Matrix.Rotation(math.radians(35), 4, "Z"))
            pa_.data.transform(Matrix.Translation(_vec_mm((0, 0, 19))))
            pa_.data.transform(Matrix.Rotation(math.radians(45 * k), 4, "Y"))
            pas.append(pa_)
        rot = juntar(f"Rotor_Compressor_{letra}", pas, col=ct)
        rot.location = _vec_mm((xt, yc - 40, zt))
        _no_eixo(rot, (xt, yc - 40, zt))
        girar_com(rot, s * razao_rotor, virabrequim)
        marca(rot)
        # downpipe: sai da turbina para trás, desce por fora e vai até a ponteira atrás do câmbio
        xd = s * 325
        dp = tubo_curvo(_u("_downpipe"), [(xt, yt + 40, zt), (xt + s * 8, yt + 62, zt + 8), (s * 345, 15, zt + 10),
                                          (s * 360, 110, cz - 30), (s * 345, 250, cz - 110), (xd, 450, cz - 130),
                                          (xd, 900, cz - 130)], 60, col=ct)
        marca(juntar(f"Downpipe_{letra}", [dp], col=ct))
        pt = tubo(_u("_ponteira"), 82, 72, 70, centro=(xd, 930, cz - 130), eixo="Y", col=ct)
        pt = marca(juntar(f"Ponteira_{letra}", [pt], col=ct))
        pt["ponta_escape"] = (xd, 965, cz - 130)
        # pressurização: sobe da saída do compressor e entra pela lateral do intercooler
        tp = tubo_curvo(_u("_pressur"), [(xt, yc, zt + 105), (xt - s * 5, yc + 5, zt + 160),
                                         (s * 220, -60, cz + 300), (s * 150, 60, cz + 320),
                                         (s * 112, 110, cz + 315)], 58, col=ct)
        marca(juntar(f"Pressurizacao_{letra}", [tp], col=ct))
    # intercooler em cima do coletor de admissão (a "caixa" da foto)
    ic = [caixa(_u("_ic_nucleo"), 200, 240, 44, centro=(cx, 180, cz + 315), col=ct)]
    for k in range(24):
        ic.append(caixa(_u("_ic_aleta"), 1, 236, 46, centro=(cx - 96 + 8.35 * k, 180, cz + 315), col=ct))
    for sx in (-1, 1):
        ic.append(cilindro(_u("_ic_tanque"), 56, 250, centro=(cx + sx * 113, 180, cz + 315), eixo="Y", segmentos=40, col=ct))
        for yy in (55, 305):
            ic.append(esfera(_u("_ic_ponta"), 56, centro=(cx + sx * 113, yy, cz + 315), segmentos=32, aneis=16, col=ct))
    ic.append(caixa(_u("_ic_tampa"), 236, 256, 5, centro=(cx, 180, cz + 339.5), col=ct))
    for k in range(5):
        ic.append(caixa(_u("_ic_nervura"), 5, 236, 7, centro=(cx - 50 + 25 * k, 180, cz + 345), col=ct))
    for px in (-108, 108):
        for py in (60, 120, 180, 240, 300):
            ic.append(_parafuso(ct, 8, 4, centro=(cx + px, py, cz + 344.4)))
    ic.append(caixa(_u("_ic_pescoco"), 110, 120, 60, centro=(cx, 180, cz + 268), col=ct))
    marca(juntar("Intercooler", ic, col=ct))
    return feitas


def oficina(col="Oficina", chao_z=-550, centro=(0, 350, 0), tamanho=(8000, 8000, 3200), esconder_estudio=True):
    """
    Cenário de OFICINA MECÂNICA em volta do motor: piso de concreto com manchas de óleo, paredes em
    duas cores, teto com calhas de luz fria, bancada com morsa e ferramentas, armário de ferramentas,
    estante com latas e caixas, pilha de pneus, tambor de óleo, quadro de ferramentas e janela.
    O motor fica num CAVALETE com rodinhas (chão em z = chao_z). Rodar de novo refaz.
    """
    for o in [o for o in bpy.data.objects if o.get(_MARCA + "_oficina")]:
        if o.type == "MESH":
            apagar(o)
        else:
            bpy.data.objects.remove(o, do_unlink=True)
    co = colecao(col)
    cx, cy, _ = centro
    lx, ly, alt = tamanho
    F = chao_z
    feitas = []

    def marca(o, mat=None):
        o[_MARCA + "_oficina"] = True
        if mat:
            aplicar_material(o, material_render(mat, "R_" + mat))
        feitas.append(o.name)
        return o

    # --- sala --------------------------------------------------------------------------------
    marca(caixa("Oficina_Piso", lx, ly, 20, centro=(cx, cy, F - 10), col=co), "concreto")
    marca(caixa("Oficina_Teto", lx, ly, 20, centro=(cx, cy, F + alt + 10), col=co), "parede_clara")
    paredes = [((cx, cy + ly / 2, F + alt / 2), (lx, 20, alt)), ((cx, cy - ly / 2, F + alt / 2), (lx, 20, alt)),
               ((cx - lx / 2, cy, F + alt / 2), (20, ly, alt)), ((cx + lx / 2, cy, F + alt / 2), (20, ly, alt))]
    marca(juntar("Oficina_Paredes", [caixa(_u("_parede"), *t, centro=c, col=co) for c, t in paredes], col=co),
          "bloco_concreto")
    faixas = [((cx, cy + ly / 2 - 12, F + 600), (lx, 6, 1200)), ((cx, cy - ly / 2 + 12, F + 600), (lx, 6, 1200)),
              ((cx - lx / 2 + 12, cy, F + 600), (6, ly, 1200)), ((cx + lx / 2 - 12, cy, F + 600), (6, ly, 1200))]
    marca(juntar("Oficina_Faixa", [caixa(_u("_faixa"), *t, centro=c, col=co) for c, t in faixas], col=co),
          "tinta_verde")
    # janela (luz de dia) na parede da esquerda
    jan = caixa("Oficina_Janela", 8, 1800, 900, centro=(cx - lx / 2 + 16, cy - 800, F + 1900), col=co)
    marca(jan, "vidro_dia")
    caixilho = [caixa(_u("_caix"), 30, 1860, 40, centro=(cx - lx / 2 + 20, cy - 800, F + 1900 + dz), col=co)
                for dz in (-470, 470, 0)]
    caixilho += [caixa(_u("_caix"), 30, 40, 940, centro=(cx - lx / 2 + 20, cy - 800 + dy, F + 1900), col=co)
                 for dy in (-920, 920, -300, 300)]
    marca(juntar("Oficina_Caixilho", caixilho, col=co), "tinta_preta")
    # calhas de luz fria no teto (emitem luz) + luzes de área que iluminam de verdade
    calhas = []
    for gx in (-1500, 1500):
        for gy in (-1200, 1600):
            calhas.append(caixa(_u("_calha"), 300, 1250, 60, centro=(cx + gx, cy + gy, F + alt - 40), col=co))
    marca(juntar("Oficina_Calhas", calhas, col=co), "tinta_branca")
    tubos = []
    for gx in (-1500, 1500):
        for gy in (-1200, 1600):
            for dx in (-60, 60):
                tubos.append(cilindro(_u("_tubo_luz"), 28, 1200, centro=(cx + gx + dx, cy + gy, F + alt - 85), eixo="Y",
                                      segmentos=16, col=co))
    marca(juntar("Oficina_Lampadas", tubos, col=co), "luz_fria")
    for gx in (-1500, 1500):
        for gy in (-1200, 1600):
            ld = bpy.data.lights.new(_u("Luz_Oficina"), "AREA")
            ld.shape, ld.size, ld.size_y, ld.energy, ld.color = "RECTANGLE", 0.35, 1.3, 70, (0.93, 0.97, 1.0)
            lo = bpy.data.objects.new(ld.name, ld)
            co.objects.link(lo)
            lo.location = _vec_mm((cx + gx, cy + gy, F + alt - 120))
            marca(lo)
    ld = bpy.data.lights.new("Luz_Janela", "AREA")
    ld.shape, ld.size, ld.size_y, ld.energy, ld.color = "RECTANGLE", 1.8, 0.9, 250, (1.0, 0.95, 0.85)
    lj = bpy.data.objects.new("Luz_Janela", ld)
    co.objects.link(lj)
    lj.location = _vec_mm((cx - lx / 2 + 60, cy - 800, F + 1900))
    lj.rotation_euler = (0, math.radians(90), 0)
    marca(lj)
    ld = bpy.data.lights.new("Luz_Frente", "AREA")          # ilumina o motor aberto (vista de frente)
    ld.shape, ld.size, ld.energy, ld.color = "DISK", 1.4, 160, (1.0, 0.97, 0.92)
    lf = bpy.data.objects.new("Luz_Frente", ld)
    co.objects.link(lf)
    lf.location = _vec_mm((cx + 300, -1500, 900))
    lf.rotation_euler = (Vector((0, 0.2, 0.2)) - lf.location).to_track_quat("-Z", "Y").to_euler()
    marca(lf)
    ld = bpy.data.lights.new("Luz_Destaque", "SPOT")
    ld.energy, ld.spot_size, ld.spot_blend, ld.color = 260, math.radians(50), 0.6, (1.0, 0.92, 0.8)
    ls = bpy.data.objects.new("Luz_Destaque", ld)
    co.objects.link(ls)
    ls.location = _vec_mm((cx - 900, cy - 1300, F + 2600))
    ls.rotation_euler = (Vector((0, 0.35, 0.15)) - ls.location).to_track_quat("-Z", "Y").to_euler()
    marca(ls)

    # --- cavalete do motor: tubo quadrado com cantos arredondados, mãos-francesas, chapas parafusadas ----
    zt = F + 120
    cav = [caixa(_u("_trilho"), 60, 1210, 60, centro=(sx * 200, 300, zt), col=co) for sx in (-1, 1)]
    cav += [caixa(_u("_travessa"), 460, 60, 60, centro=(0, yy, zt), col=co) for yy in (-250, 300, 700, 875)]
    paraf_cav = []
    for sx in (-1, 1):
        for yy in (200, 300):
            cav.append(caixa(_u("_coluna"), 60, 60, 60 - zt + 20, centro=(sx * 200, yy, (zt + 80) / 2), col=co))
            cav.append(caixa(_u("_braco"), 112, 60, 20, centro=(sx * 179, yy, 75), col=co))
            cav.append(caixa(_u("_chapa"), 8, 80, 40, centro=(sx * 119, yy, 80), col=co))
            for dy in (-25, 25):
                for dz in (-10, 10):
                    pf = _parafuso(co, 10, 5, centro=(sx * (123 + 2.9), yy + dy, 80 + dz), eixo="X")
                    if sx < 0:
                        pf.data.transform(Matrix.Rotation(math.pi, 4, "Z"))
                    paraf_cav.append(pf)
            for dy in (-1, 1):                     # mão-francesa na base da coluna
                cav.append(perfil_extrudado(_u("_mao_fr"), [(yy + dy * 30, zt + 30), (yy + dy * 120, zt + 30),
                                                            (yy + dy * 30, zt + 120)], 8,
                                            centro=(sx * 200, 0, 0), plano="YZ", col=co))
        cav.append(caixa(_u("_col_rad"), 50, 50, (centro[2] + 40) - zt, centro=(sx * 240, -250, (zt + centro[2] + 40) / 2),
                         col=co))
    cav.append(caixa(_u("_col_cambio"), 60, 60, -10 - zt, centro=(0, 700, (zt - 10) / 2), col=co))
    cav.append(caixa(_u("_berco"), 120, 80, 14, centro=(0, 700, -14), col=co))
    for sx in (-1, 1):                              # placas dos rodízios
        for yy in (-250, 875):
            cav.append(caixa(_u("_placa_rod"), 110, 110, 8, centro=(sx * 200, yy, zt - 34), col=co))
    c_ = marca(juntar("Cavalete", cav, col=co), "tinta_azul")
    bevel(c_, 4.0)
    marca(juntar("Cavalete_Parafusos", paraf_cav, col=co), "aco_zincado")
    rodas, cubos = [], []
    for sx in (-1, 1):
        for yy in (-250, 875):
            rodas.append(torus(_u("_pneu_rod"), 72, 28, centro=(sx * 200, yy + 25, F + 50), eixo="X", segmentos=40,
                               segmentos_tubo=12, col=co))
            cubos.append(cilindro(_u("_cubo_rod"), 56, 30, centro=(sx * 200, yy + 25, F + 50), eixo="X", col=co))
            cubos.append(caixa(_u("_garfo"), 6, 70, 70, centro=(sx * 200 - 20, yy + 12, F + 85), col=co))
            cubos.append(caixa(_u("_garfo"), 6, 70, 70, centro=(sx * 200 + 20, yy + 12, F + 85), col=co))
            cubos.append(cilindro(_u("_pivo_rod"), 40, 20, centro=(sx * 200, yy, zt - 48), col=co))
    marca(juntar("Cavalete_Rodas", rodas, col=co), "borracha")
    marca(juntar("Cavalete_Rodizios", cubos, col=co), "aco_zincado")

    # --- bancada com morsa e ferramentas (parede do fundo) --------------------------------------
    yb = cy + ly / 2 - 400
    banc = [caixa(_u("_tampo"), 2400, 750, 50, centro=(cx, yb, F + 900), col=co)]
    for sx in (-1, 1):
        for sy in (-1, 1):
            banc.append(caixa(_u("_perna"), 60, 60, 875, centro=(cx + sx * 1140, yb + sy * 320, F + 437), col=co))
    banc.append(caixa(_u("_prateleira_b"), 2300, 650, 25, centro=(cx, yb, F + 250), col=co))
    marca(juntar("Bancada", banc, col=co), "madeira_oficina")
    morsa = [caixa(_u("_morsa_base"), 160, 220, 60, centro=(cx - 800, yb - 250, F + 955), col=co),
             caixa(_u("_morsa_mord"), 160, 40, 110, centro=(cx - 800, yb - 330, F + 1040), col=co),
             caixa(_u("_morsa_mord2"), 160, 40, 110, centro=(cx - 800, yb - 220, F + 1040), col=co),
             cilindro(_u("_morsa_fuso"), 24, 220, centro=(cx - 800, yb - 420, F + 1010), eixo="Y", col=co),
             cilindro(_u("_morsa_cabo"), 16, 220, centro=(cx - 800, yb - 530, F + 1010), eixo="X", col=co)]
    marca(juntar("Morsa", morsa, col=co), "tinta_azul")
    ferr = []
    for k in range(5):                                  # chaves de boca deitadas na bancada
        x_ = cx - 200 + k * 90
        ferr.append(caixa(_u("_chave"), 22, 260 - k * 20, 6, centro=(x_, yb - 150, F + 928), col=co))
        ferr.append(cilindro(_u("_boca"), 44 - k * 3, 6, centro=(x_, yb - 150 - (130 - k * 10), F + 928), segmentos=6,
                             col=co))
    marca(juntar("Ferramentas", ferr, col=co), "aco_polido")
    martelo = [cilindro(_u("_cabo_m"), 30, 320, centro=(cx + 500, yb - 100, F + 940), eixo="X", col=co)]
    marca(juntar("Martelo_Cabo", martelo, col=co), "madeira_oficina")
    marca(juntar("Martelo_Cabeca", [caixa(_u("_cab_m"), 40, 130, 40, centro=(cx + 670, yb - 100, F + 945), col=co)],
                 col=co), "aco_escuro")
    # quadro de ferramentas na parede
    marca(caixa("Quadro_Ferramentas", 1800, 20, 900, centro=(cx, cy + ly / 2 - 22, F + 1750), col=co), "madeira_oficina")
    pend = []
    for k in range(9):
        pend.append(caixa(_u("_ferr_parede"), 30, 12, 250 + (k % 3) * 60, centro=(cx - 700 + k * 175, cy + ly / 2 - 40,
                                                                                 F + 1750), col=co))
    marca(juntar("Ferramentas_Parede", pend, col=co), "aco_escuro")

    # --- armário de ferramentas vermelho (gavetas) ---------------------------------------------
    xa, ya = cx - 2600, cy + ly / 2 - 350
    marca(caixa("Armario", 760, 480, 1050, centro=(xa, ya, F + 525 + 60), col=co), "tinta_vermelha")
    gav = []
    for k in range(6):
        zk = F + 160 + k * 160
        gav.append(caixa(_u("_gaveta"), 700, 6, 140, centro=(xa, ya - 243, zk + 60), col=co))
        gav.append(caixa(_u("_puxador"), 500, 20, 16, centro=(xa, ya - 256, zk + 110), col=co))
    marca(juntar("Armario_Gavetas", gav, col=co), "aco_polido")
    marca(juntar("Armario_Rodas", [cilindro(_u("_r_arm"), 60, 30, centro=(xa + sx * 320, ya + sy * 180, F + 30),
                                            eixo="X", col=co) for sx in (-1, 1) for sy in (-1, 1)], col=co), "borracha")

    # --- estante com latas e caixas (parede da direita) -----------------------------------------
    xe = cx + lx / 2 - 250
    est = []
    for k in range(4):
        est.append(caixa(_u("_prat"), 400, 1600, 20, centro=(xe, cy + 1200, F + 300 + k * 550), col=co))
    for sy in (-1, 1):
        for sx in (-1, 1):
            est.append(caixa(_u("_mont"), 30, 30, 1950, centro=(xe + sx * 185, cy + 1200 + sy * 785, F + 975), col=co))
    marca(juntar("Estante", est, col=co), "aco_escuro")
    latas = []
    for k in range(4):
        for j in range(6):
            if (k + j) % 3 == 0:
                continue
            latas.append(cilindro(_u("_lata"), 110, 160, centro=(xe, cy + 600 + j * 230, F + 310 + k * 550 + 90),
                                  segmentos=24, col=co))
    marca(juntar("Latas_Oleo", latas, col=co), "tinta_amarela")
    caixas_ = [caixa(_u("_caixa_est"), 300, 260 + 40 * (j % 2), 200, centro=(xe, cy + 650 + j * 330, F + 860 + 110 + 550 * (j % 2)),
                     col=co) for j in range(4)]
    marca(juntar("Caixas_Papelao", caixas_, col=co), "papelao")

    # --- pneus empilhados e tambor de óleo --------------------------------------------------------
    pneus = [torus(_u("_pneu"), 520, 170, centro=(cx + 2700, cy - 2600, F + 85 + 170 * k), segmentos=48,
                   segmentos_tubo=16, col=co) for k in range(4)]
    marca(juntar("Pneus", pneus, col=co), "borracha")
    tamb = [cilindro("Tambor", 580, 880, centro=(cx - 2900, cy - 2700, F + 440), segmentos=48, col=co)]
    tamb += [torus(_u("_aro_t"), 586, 14, centro=(cx - 2900, cy - 2700, F + z_), segmentos=48, segmentos_tubo=8, col=co)
             for z_ in (300, 600)]
    marca(juntar("Tambor_Oleo", tamb, col=co), "tinta_azul")

    # --- realismo: porta de enrolar, vigas, elevador, guincho, compressor, extintor, faixas, macaco -----
    yf = cy - ly / 2                                   # parede da frente
    porta = [caixa(_u("_lamina"), 3000, 30, 88, centro=(cx + 1500, yf + 25, F + 420 + 95 * k_), col=co)
             for k_ in range(23)]
    porta += [caixa(_u("_guia"), 80, 60, 2700, centro=(cx + 1500 + sx * 1540, yf + 30, F + 1350), col=co)
              for sx in (-1, 1)]
    porta.append(cilindro(_u("_rolo"), 380, 3200, centro=(cx + 1500, yf + 200, F + 2850), eixo="X", col=co))
    marca(juntar("Porta_Enrolar", porta, col=co), "chapa_galvanizada")
    marca(caixa("Porta_Fresta_Luz", 3000, 4, 360, centro=(cx + 1500, yf + 12, F + 190), col=co), "vidro_dia")
    vigas = []
    for gx in (-2200, 0, 2200):
        vigas += [caixa(_u("_mesa_v"), 160, ly, 14, centro=(cx + gx, cy, F + alt - 7), col=co),
                  caixa(_u("_alma_v"), 10, ly, 300, centro=(cx + gx, cy, F + alt - 164), col=co),
                  caixa(_u("_mesa_v"), 160, ly, 14, centro=(cx + gx, cy, F + alt - 321), col=co)]
    marca(juntar("Vigas_Teto", vigas, col=co), "tinta_cinza")
    eletro = [cilindro(_u("_eletroduto"), 32, ly - 100, centro=(cx - lx / 2 + 60, cy, F + 2400 + dz), eixo="Y",
                       segmentos=16, col=co) for dz in (0, 50)]
    eletro += [caixa(_u("_caixa_luz"), 300, 120, 400, centro=(cx - lx / 2 + 70, cy + 2600, F + 1500), col=co)]
    marca(juntar("Eletrodutos", eletro, col=co), "chapa_galvanizada")
    # elevador automotivo de 2 colunas no fundo à direita
    ele = []
    for xx in (cx + 1700, cx + 3300):
        ele += [caixa(_u("_col_ele"), 280, 320, 2900, centro=(xx, cy + 3200, F + 1450), col=co),
                caixa(_u("_base_ele"), 500, 500, 20, centro=(xx, cy + 3200, F + 10), col=co),
                caixa(_u("_braco_ele"), 900, 90, 70, centro=(xx + (450 if xx < cx + 2500 else -450) * 0.9,
                                                              cy + 3050, F + 420), col=co)]
    ele.append(caixa(_u("_viga_ele"), 1880, 200, 160, centro=(cx + 2500, cy + 3200, F + 2980), col=co))
    marca(juntar("Elevador_Automotivo", ele, col=co), "tinta_vermelha")
    # guincho de motor (girafa) amarelo
    xg, yg = cx - 1700, cy + 300
    gui = [caixa(_u("_pe_gui"), 90, 1400, 90, centro=(xg + sx * 300, yg, F + 45), col=co) for sx in (-1, 1)]
    gui += [caixa(_u("_trav_gui"), 690, 90, 90, centro=(xg, yg + 650, F + 45), col=co),
            caixa(_u("_mastro"), 100, 100, 1500, centro=(xg, yg + 650, F + 840), col=co)]
    lanca = caixa(_u("_lanca"), 90, 1300, 90, centro=(0, 0, 0), col=co)
    lanca.data.transform(Matrix.Rotation(math.radians(-18), 4, "X"))
    lanca.location = _vec_mm((xg, yg + 100, F + 1750))
    gui.append(lanca)
    gui.append(cilindro(_u("_pistao_gui"), 60, 900, centro=(xg, yg + 400, F + 1200), segmentos=24, col=co))
    marca(juntar("Guincho_Motor", gui, col=co), "tinta_amarela")
    marca(juntar("Guincho_Corrente", [cilindro(_u("_corrente"), 12, 500, centro=(xg, yg - 520, F + 1260), segmentos=8,
                                                col=co),
                                       torus(_u("_gancho"), 60, 12, centro=(xg, yg - 520, F + 990), eixo="Y",
                                             segmentos=24, segmentos_tubo=8, col=co)], col=co), "aco_escuro")
    for sx in (-1, 1):
        for yy in (yg - 650, yg + 650):
            marca(juntar(_u("Guincho_Roda"), [cilindro(_u("_rg"), 80, 30, centro=(xg + sx * 300, yy, F + 40), eixo="X",
                                                       col=co)], col=co), "borracha")
    # compressor de ar (tanque deitado) e mangueira
    xc_, yc_ = cx - lx / 2 + 500, cy + 1900
    comp_ar = [cilindro(_u("_tanque_ar"), 420, 1000, centro=(xc_, yc_, F + 330), eixo="Y", segmentos=48, col=co),
               esfera(_u("_tampo_ar"), 420, centro=(xc_, yc_ - 500, F + 330), segmentos=48, aneis=24, col=co),
               esfera(_u("_tampo_ar2"), 420, centro=(xc_, yc_ + 500, F + 330), segmentos=48, aneis=24, col=co)]
    marca(juntar("Compressor_Ar", comp_ar, col=co), "tinta_vermelha")
    marca(juntar("Compressor_Motor", [caixa(_u("_motor_ar"), 260, 360, 240, centro=(xc_, yc_ - 150, F + 660), col=co),
                                       cilindro(_u("_cabecote_ar"), 160, 220, centro=(xc_, yc_ + 220, F + 640),
                                                segmentos=32, col=co)], col=co), "tinta_cinza")
    marca(juntar("Compressor_Mangueira", [tubo_curvo(_u("_mang_ar"), [(xc_, yc_ + 220, F + 760), (xc_ + 300, yc_, F + 400),
                                                                     (xc_ + 600, yc_ - 400, F + 30),
                                                                     (xc_ + 1100, yc_ - 800, F + 15)], 14, col=co)],
                 col=co), "tinta_amarela")
    # extintor, relógio e cartazes nas paredes
    marca(juntar("Extintor", [cilindro(_u("_ext"), 160, 520, centro=(cx - lx / 2 + 110, cy - 400, F + 1000), segmentos=32,
                                       col=co),
                              esfera(_u("_ext_topo"), 160, centro=(cx - lx / 2 + 110, cy - 400, F + 1260), col=co)],
                 col=co), "tinta_vermelha")
    marca(juntar("Relogio", [cilindro(_u("_rel"), 320, 40, centro=(cx + 900, cy + ly / 2 - 30, F + 2400), eixo="Y",
                                      segmentos=48, col=co)], col=co), "tinta_branca")
    for i_, (mat_, x_) in enumerate((("tinta_vermelha", -1400), ("tinta_amarela", 1500), ("tinta_azul", 2100))):
        marca(caixa(f"Cartaz_{i_ + 1}", 500, 6, 700, centro=(cx + x_, cy + ly / 2 - 18, F + 1800), col=co), mat_)
    # faixas amarelas no chão em volta da área do motor, ralo e macaco hidráulico
    fx = [caixa(_u("_faixa_chao"), 80, 3200, 2, centro=(sx * 1300, 330, F + 1), col=co) for sx in (-1, 1)]
    fx += [caixa(_u("_faixa_chao"), 2680, 80, 2, centro=(0, 330 + sy * 1600, F + 1), col=co) for sy in (-1, 1)]
    marca(juntar("Faixas_Chao", fx, col=co), "tinta_amarela")
    marca(caixa("Ralo", 600, 200, 4, centro=(cx + 700, cy - 1700, F + 2), col=co), "aco_escuro")
    mac = [caixa(_u("_mac_corpo"), 300, 700, 140, centro=(cx + 1100, cy - 900, F + 110), col=co),
           cilindro(_u("_mac_braco"), 50, 600, centro=(cx + 1100, cy - 1400, F + 380), eixo="Y", col=co)]
    marca(juntar("Macaco_Hidraulico", mac, col=co), "tinta_vermelha")

    # --- esconde o estúdio (luz e chão de antes) -----------------------------------------------
    if esconder_estudio and "Estudio" in bpy.data.collections:
        for o in bpy.data.collections["Estudio"].objects:
            o.hide_render = True
            o.hide_set(True)
    w = bpy.context.scene.world
    if w and w.use_nodes:
        fundo = next((n_ for n_ in w.node_tree.nodes if n_.type == "BACKGROUND"), None)
        if fundo:
            fundo.inputs["Color"].default_value = (0.11, 0.115, 0.12, 1.0)     # reflexo nos metais polidos
            fundo.inputs["Strength"].default_value = 1.0
    return feitas


# ============================================================
# 14. GEOMETRIA v2 DA CARCAÇA (bloco, cabeçotes, tampas, cárter com formas de peça fundida)
# ============================================================
# Mesmo "envelope" interno das funções da seção 10 (camisas, cavidade do virabrequim, deck, trilho do
# cárter), então pistões, bielas e virabrequim continuam sem encostar. Por fora: forma de peça de verdade.

def _resolver(nome, positivas, negativas, col):
    """Junta as peças positivas, tira as negativas e resolve TUDO num boolean só (com auto-interseção):
    bem mais rápido e limpo do que dezenas de booleans seguidos."""
    base = juntar(nome, positivas, col=col)
    if negativas:
        neg = juntar(_u("_negativo"), negativas, col=col)
        neg.hide_set(True)
        md = base.modifiers.new("_Resolve", "BOOLEAN")
        md.operation, md.solver, md.object = "DIFFERENCE", "EXACT", neg
        md.use_self = md.use_hole_tolerant = True
        _aplicar_modificador(base, md)
        apagar(neg)
    return base


def bloco_motor_v2(col, ys_a, ys_b, centro=(0, 0, 150), angulo_banco=45, diametro=86, deck=222,
                   parede=9, raio_carcaca=95, d_mancal=60, nome="Bloco"):
    """
    Bloco em V "fundido": camisas aparentes nas laterais (cada cilindro faz um gomo), ressaltos dos
    parafusos do cabeçote, trilho do cárter mais grosso e apoios do cavalete. Por dentro é igual ao
    bloco_motor_v (mesmas camisas, cavidade e mancais).
    """
    cx, cy, cz = centro
    y0, y1 = _extensao_y(ys_a, ys_b, diametro, parede)
    comp, ym = y1 - y0, (y0 + y1) / 2
    meia = raio_carcaca + parede
    z_trilho = cz - raio_carcaca - 5
    alto_carc = cz + 60 - z_trilho
    mais = [caixa(_u("_carcaca"), 2 * meia, comp, alto_carc - 0.6, centro=(cx, ym, z_trilho + 0.6 + (alto_carc - 0.6) / 2),
                  col=col),                              # (começa 0,6 mm acima: fundo não fica no mesmo plano do trilho)
            caixa(_u("_trilho"), 2 * meia + 8, comp, 12, centro=(cx, ym, z_trilho + 6), col=col)]
    for ang, ys in ((-angulo_banco, ys_a), (angulo_banco, ys_b)):
        t = caixa(_u("_torre"), diametro + 14, comp, deck, col=col)
        mais.append(_alinhar_ao_cilindro(t, ang, ym, deck / 2, centro))
        for y in ys:                                            # gomo de cada camisa
            g = cilindro(_u("_gomo"), diametro + 26, deck - 70.6, segmentos=64, col=col)     # 0,6 mm abaixo do deck
            mais.append(_alinhar_ao_cilindro(g, ang, y, (deck - 0.6 + 70) / 2, centro))
        yb = sorted(ys)
        pos_paraf = [yb[0] - 50] + [(a_ + b_) / 2 for a_, b_ in zip(yb, yb[1:])] + [yb[-1] + 50]
        for y in pos_paraf:                                     # ressaltos dos parafusos do cabeçote
            for lado in (-1, 1):
                r_ = cilindro(_u("_ressalto"), 18, 43.4, segmentos=24, col=col)
                _no_banco(r_, ang, y, deck - 22.3, lado * (diametro / 2 + 11), centro)
                mais.append(r_)
    zc = VALV["z_comando"]                                      # túnel do comando no meio do V
    mais.append(cilindro(_u("_tunel_cmd"), 86, comp - 0.6, centro=(cx, ym, zc), eixo="Y", segmentos=64, col=col))
    for sx in (-1, 1):                                          # apoios do cavalete (onde os braços parafusam)
        for yy in (200, 300):
            mais.append(caixa(_u("_apoio"), 12, 76, 40, centro=(sx * (meia + 5), yy, z_trilho + 30), col=col))
    interno = comp - 2 * parede
    menos = [cilindro(_u("_cavidade"), 2 * raio_carcaca, interno, centro=(cx, ym, cz), eixo="Y", col=col),
             caixa(_u("_abertura"), 2 * raio_carcaca, interno, cz - z_trilho + 14,
                   centro=(cx, ym, (z_trilho + cz) / 2 - 6), col=col),
             cilindro(_u("_mancais"), d_mancal + 1, comp + 2, centro=(cx, ym, cz), eixo="Y", col=col)]
    s_ini = 40
    for ang, ys in ((-angulo_banco, ys_a), (angulo_banco, ys_b)):
        for y in ys:
            f = cilindro(_u("_camisa"), diametro + 1, deck + 1 - s_ini, col=col)
            menos.append(_alinhar_ao_cilindro(f, ang, y, (deck + 1 + s_ini) / 2, centro))
    menos.append(cilindro(_u("_furo_cmd"), 66, comp + 2, centro=(cx, ym, zc), eixo="Y", segmentos=64, col=col))
    for nome_, ang, ycil, tipo, yv, bico in _valvulas_lista(ys_a, ys_b, angulo_banco):     # alojamento dos tuchos
        u = _direcao(ang)
        f = cilindro(_u("_furo_tucho"), VALV["tucho_d"] + 2, 80, segmentos=24, col=col)
        f.rotation_euler = (0, math.radians(ang), 0)
        f.location = _vec_mm(Vector((cx, yv, zc)) + u * (VALV["r_base"] + 36))
        menos.append(f)
    menos += _furos_varetas(col, ys_a, ys_b, angulo_banco, centro)
    b = _resolver(nome, mais, menos, col)
    bevel(b, 2.5)
    return b


def cabecotes_v2(col_cab, col_tampa, ys_a, ys_b, centro=(0, 0, 150), angulo_banco=45, diametro=86, deck=222,
                 parede=9, altura_cabecote=55, altura_tampa=38, letreiro="BITURBO"):
    """
    Cabeçotes com laterais chanfradas, ressaltos dos parafusos e o alojamento de cada vela; tampas de
    válvulas "fundidas" (borda, laterais inclinadas, topo abaulado) com LETREIRO em relevo atrás.
    Mesmas alturas da seção 10 (deck 222, cabeçote 55, tampa 38).
    """
    y0, y1 = _extensao_y(ys_a, ys_b, diametro, parede)
    comp, ym = y1 - y0, (y0 + y1) / 2
    meia = (diametro + 2 * parede + 6) / 2                 # 55
    s0, s1, s2 = deck, deck + altura_cabecote, deck + altura_cabecote + altura_tampa
    feitos = {}
    for letra, ang, ys in (("A", -angulo_banco, ys_a), ("B", angulo_banco, ys_b)):
        fora = -1 if ang < 0 else 1
        perfil = [(-meia, s0), (meia, s0), (meia, s1 - 15), (meia - 6, s1), (-meia + 6, s1), (-meia, s1 - 15)]
        mais = [perfil_extrudado(_u("_cab"), perfil, comp, plano="XZ", col=col_cab)]
        yb = sorted(ys)
        for y in [yb[0] - 50] + [(a_ + b_) / 2 for a_, b_ in zip(yb, yb[1:])] + [yb[-1] + 50]:
            for lado in (-1, 1):
                mais.append(cilindro(_u("_ress_cab"), 18, 30, centro=(lado * (meia + 2), y - ym, s0 + 15),
                                     segmentos=24, col=col_cab))
        for y in ys:                                       # bossa da vela (lado de fora)
            mais.append(cilindro(_u("_bossa_vela"), 34, 12, centro=(fora * (meia + 3), y + 34 - ym, s1 - 15),
                                 eixo="X", segmentos=32, col=col_cab))
        menos = [cilindro(_u("_poco_vela"), 22, 30, centro=(fora * (meia + 4), y + 34 - ym, s1 - 15), eixo="X",
                          segmentos=24, col=col_cab) for y in ys]
        dentro = -fora
        for y in ys:                                       # câmara de combustão em cima de cada cilindro
            menos.append(cilindro(_u("_camara"), diametro - 2, 9, centro=(0, y - ym, s0 + 3.5), segmentos=64, col=col_cab))
            for dy in (-VALV["dy"], VALV["dy"]):
                yv = y + dy - ym
                menos.append(cilindro(_u("_guia"), 10, 26, centro=(0, yv, VALV["s_sede"] + 11), segmentos=16, col=col_cab))
                menos.append(cilindro(_u("_aloj_mola"), 28, 40, centro=(0, yv, 250 + 20), segmentos=32, col=col_cab))
                # furo da vareta: do tucho (embaixo, no vale) até a ponta do balancim
                lado_t = VALV["z_comando"] - centro[2]
                lado_t = lado_t * math.cos(math.radians(45))
                p0 = Vector((dentro * lado_t, 0, lado_t + VALV["r_base"] + VALV["tucho_comp"] - 4))
                p1 = Vector((dentro * VALV["push_lado"], 0, VALV["s_balancim"] - 4))
                dd = p1 - p0
                fv = cilindro(_u("_furo_vareta"), 14, dd.length + 10, segmentos=16, col=col_cab)
                fv.rotation_euler = (0, math.atan2(dd.x, dd.z), 0)
                fv.location = _vec_mm((p0 + p1) / 2 + Vector((0, yv, 0)))
                menos.append(fv)
        c = _resolver(f"Cabecote_{letra}", mais, menos, col_cab)
        _no_banco(c, ang, ym, 0, 0, centro)
        bevel(c, 2.5)
        feitos[c.name] = c
        # tampa de válvulas fundida
        comp_t = comp - 24
        pt = [(-50, s1), (50, s1), (50, s1 + 5), (46, s1 + 7), (43, s1 + 28), (36, s1 + 35), (24, s2 + 0.5),
              (0, s2 + 1.5), (-24, s2 + 0.5), (-36, s1 + 35), (-43, s1 + 28), (-46, s1 + 7), (-50, s1 + 5)]
        t = perfil_extrudado(f"Tampa_Valvulas_{letra}", pt, comp_t, plano="XZ", col=col_tampa)
        # oca por dentro (3 mm de parede): os balancins trabalham aí dentro
        pi = [(-47, s1 - 1), (47, s1 - 1), (47, s1 + 5), (43, s1 + 7), (40, s1 + 26), (33, s1 + 32), (22, s2 - 2.5),
              (0, s2 - 1.5), (-22, s2 - 2.5), (-33, s1 + 32), (-40, s1 + 26), (-43, s1 + 7), (-47, s1 + 5)]
        boolean(t, perfil_extrudado(_u("_oco_tampa"), pi, comp_t - 6, plano="XZ", col=col_tampa))
        _no_banco(t, ang, ym, 0, 0, centro)
        bevel(t, 5.0, segmentos=4)
        suavizar(t, 40)
        feitos[t.name] = t
    return feitos


def letreiro_tampas(texto="BITURBO", col="Detalhes", dentro_de="V8", ys_a=(11, 111, 211, 311), ys_b=(35, 135, 235, 335),
                    centro=(0, 0, 150), angulo_banco=45, diametro=86, parede=9, deck=222, altura_cabecote=55,
                    altura_tampa=38, tamanho=15):
    """Letreiro em relevo no topo de trás das duas tampas de válvulas (texto lido de frente para trás)."""
    y0, y1 = _extensao_y(ys_a, ys_b, diametro, parede)
    ym = (y0 + y1) / 2
    s_topo = deck + altura_cabecote + altura_tampa + 1.6
    c = colecao(col, dentro_de)
    pecas = []
    for ang in (-angulo_banco, angulo_banco):
        cu = bpy.data.curves.new(_u("_letreiro"), "FONT")
        cu.body, cu.size, cu.extrude = texto, mm(tamanho), mm(1.0)
        cu.align_x, cu.align_y = "CENTER", "CENTER"
        tmp = bpy.data.objects.new("_letreiro", cu)
        c.objects.link(tmp)
        dg = bpy.context.evaluated_depsgraph_get()
        dg.update()
        me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg), depsgraph=dg)
        bpy.data.objects.remove(tmp, do_unlink=True)
        bpy.data.curves.remove(cu)
        # lê ao longo do motor, de pé para quem olha a tampa pelo lado de fora (A: para a frente, B: para trás)
        me.transform(Matrix.Rotation(math.radians(-90 if ang < 0 else 90), 4, "Z"))
        o = bpy.data.objects.new(_u("_letreiro_o"), me)
        c.objects.link(o)
        _no_banco(o, ang, y1 - 50, s_topo, 0, centro)
        pecas.append(o)
    j = juntar("Letreiro_Tampas", pecas, col=c)
    j[_MARCA] = True
    return j


def carter_v2(col, ys_a, ys_b, centro=(0, 0, 150), diametro=86, parede=9, raio_carcaca=95, espessura=4,
              fundo_raso=5, fundo_poco=-55, nome="Carter"):
    """Cárter estampado: raso na frente, POÇO fundo atrás (onde fica o óleo), com rampa entre os dois."""
    cx, cy, cz = centro
    y0, y1 = _extensao_y(ys_a, ys_b, diametro, parede)
    zt = cz - raio_carcaca - 5
    larg = 2 * (raio_carcaca + parede)
    ya, yb_ = 205, 255                                       # começo e fim da rampa
    fora_ = [(y0, zt), (y1, zt), (y1, fundo_poco + 12), (y1 - 12, fundo_poco), (yb_, fundo_poco),
             (ya, fundo_raso), (y0 + 12, fundo_raso), (y0, fundo_raso + 12)]
    e = espessura
    dentro = [(y0 + e, zt + 2), (y1 - e, zt + 2), (y1 - e, fundo_poco + 12 + e * 0.4), (y1 - 12 - e * 0.4, fundo_poco + e),
              (yb_ + e * 0.4, fundo_poco + e), (ya + e * 0.4, fundo_raso + e), (y0 + 12 + e * 0.4, fundo_raso + e),
              (y0 + e, fundo_raso + 12 + e * 0.4)]
    o = perfil_extrudado(nome, fora_, larg, centro=(cx, 0, 0), plano="YZ", col=col)
    boolean(o, perfil_extrudado(_u("_oco_carter"), dentro, larg - 2 * e, centro=(cx, 0, 0), plano="YZ", col=col))
    bevel(o, 3.0)
    return o


def refazer_carcaca_v2(ys_a=(11, 111, 211, 311), ys_b=(35, 135, 235, 335), ate_y=173, dentro_de="V8"):
    """
    Troca bloco, cabeçotes, tampas e cárter (e as metades "_Frente") pelas versões v2 e divide de novo
    em trás/frente no mesmo plano. Materiais e acabamento são reaplicados depois (oficina_biturbo_v8).
    """
    nomes = ["Bloco", "Cabecote_A", "Cabecote_B", "Tampa_Valvulas_A", "Tampa_Valvulas_B", "Carter"]
    for n in nomes:
        for nn in (n, n + "_Frente"):
            if nn in bpy.data.objects:
                apagar(nn)
    cb, cc, ctp, ccr = (colecao(n, dentro_de) for n in ("Bloco", "Cabecotes", "Tampas_Valvulas", "Carter"))
    bloco_motor_v2(cb, ys_a, ys_b)
    cabecotes_v2(cc, ctp, ys_a, ys_b)
    carter_v2(ccr, ys_a, ys_b)
    dividir_frente_tras(nomes, ate_y, col_frente="Carcaca_Frente", dentro_de=dentro_de, sobrepostas=True)
    for n in nomes:
        obj(n)["mcp3d_v2"] = True
    return nomes


# ============================================================
# 15. COMANDO, CORRENTE, TREM DE VÁLVULAS, MANCAIS, BOMBA DE ÓLEO, INJETORES E CHAMAS
# ============================================================
# V8 de varetas (comando no bloco). Comando no meio do V, acima do virabrequim, girando a METADE da
# rotação (corrente 21:42). Cada cilindro: válvula de admissão (y - 24) e de escape (y + 24).
# A animação (anim3d.animar_valvulas_v8) lê as propriedades gravadas nas peças.

VALV = {
    "z_comando": 262,        # mm: eixo do comando (112 acima do virabrequim)
    "r_base": 24, "levante": 7, "meia_duracao": 70,      # came: raio base, levante e meia duração (graus do came)
    "dy": 24,                # válvulas a ±24 mm do centro do cilindro
    "tucho_comp": 40, "tucho_d": 20,
    "piv_lado": 19, "push_lado": 34, "s_balancim": 294,  # balancim: pivô, ponta da vareta, altura
    "s_sede": 230,           # teto da câmara = topo da cabeça da válvula fechada
    "s_ponta_valv": 292,     # ponta da haste
    # PMS de explosão (graus do virabrequim, 0–720) — virabrequim plano, explosões alternando as bancadas
    "pms": {"B1": 45, "A2": 135, "B2": 225, "A1": 315, "B4": 405, "A3": 495, "B3": 585, "A4": 675},
    "pico_esc": 255, "pico_adm": 470,                     # pico de abertura depois do PMS de explosão
}


def perfil_came(rb=None, levante=None, meia=None, passo=3):
    """Pontos do perfil do came [(ângulo relativo ao bico em graus, raio mm)]."""
    rb = VALV["r_base"] if rb is None else rb
    levante = VALV["levante"] if levante is None else levante
    meia = VALV["meia_duracao"] if meia is None else meia
    pts = []
    for a in range(-180, 180, passo):
        f = math.cos(math.radians(a * 90.0 / meia)) ** 2 if abs(a) < meia else 0.0
        pts.append((a, rb + levante * f))
    return pts


def levante_tucho(bico_graus, direcao_graus):
    """Quanto o tucho (pé chato) sobe: maior projeção do perfil na direção do tucho (sem atravessar)."""
    return max(r * math.cos(math.radians(bico_graus + a - direcao_graus)) for a, r in perfil_came())


def _valvulas_lista(ys_a, ys_b, angulo_banco):
    """[(cilindro, bancada_ang, y_cil, tipo, y_valvula, bico_do_came)] para as 16 válvulas."""
    out = []
    for letra, ang, ys in (("A", -angulo_banco, ys_a), ("B", angulo_banco, ys_b)):
        for k, y in enumerate(ys, start=1):
            nome = f"{letra}{k}"
            pms = VALV["pms"][nome]
            for tipo, dy, pico in (("Adm", -VALV["dy"], VALV["pico_adm"]), ("Esc", VALV["dy"], VALV["pico_esc"])):
                pico_v = (pms + pico) % 720
                bico = ang - pico_v / 2.0                 # o came gira giro/2: no pico o bico aponta para o tucho
                out.append((nome, ang, y, tipo, y + dy, bico))
    return out


def _furos_varetas(col, ys_a, ys_b, angulo_banco=45, centro=(0, 0, 150), d=14):
    """Cortadores (cilindros) ao longo do caminho de cada vareta: furam bloco, junta e cabeçote."""
    lado_t = (VALV["z_comando"] - centro[2]) * math.cos(math.radians(45))
    s_t = lado_t + VALV["r_base"] + VALV["tucho_comp"] - 4
    cortes = []
    for nome, ang, ycil, tipo, yv, bico in _valvulas_lista(ys_a, ys_b, angulo_banco):
        dentro = 1 if ang < 0 else -1
        p0 = _ponto_banco(ang, yv, s_t, dentro * lado_t, centro)
        p1 = _ponto_banco(ang, yv, VALV["s_balancim"] - 4, dentro * VALV["push_lado"], centro)
        dd = p1 - p0
        f = cilindro(_u("_furo_vareta"), d, dd.length + 10, segmentos=16, col=col)
        f.rotation_euler = (0, math.atan2(dd.x, dd.z), 0)
        f.location = _vec_mm((p0 + p1) / 2)
        cortes.append(f)
    return cortes


def comando_valvulas_v8(col="Trem_Valvulas", dentro_de="V8", ys_a=(11, 111, 211, 311), ys_b=(35, 135, 235, 335),
                        centro=(0, 0, 150), angulo_banco=45, virabrequim="Virabrequim", diametro=86, parede=9):
    """
    COMANDO DE VÁLVULAS (16 cames no meio do V) + ENGRENAGENS e CORRENTE de distribuição na frente +
    TREM DE VÁLVULAS de cada cilindro: tucho, vareta, balancim (com pedestal) e válvula com mola.
    As peças móveis ficam na posição de válvula fechada; anim3d.animar_valvulas_v8 faz tudo trabalhar.
    """
    for o in [o for o in bpy.data.objects if o.get(_MARCA + "_valv")]:
        apagar(o)
    cv = colecao(col, dentro_de)
    cx, cy, cz = centro
    zc = VALV["z_comando"]
    y0, y1 = _extensao_y(ys_a, ys_b, diametro, parede)
    feitas = []

    def marca(o):
        o[_MARCA + "_valv"] = True
        feitas.append(o.name)
        return o

    lista = _valvulas_lista(ys_a, ys_b, angulo_banco)
    # --- comando: eixo + mancais + 16 cames (perfil de verdade, com o bico na fase certa) ----------
    pecas = [cilindro(_u("_eixo_cmd"), 40, (y1 - 3) - (y0 - 11), centro=(cx, ((y1 - 3) + (y0 - 11)) / 2, zc), eixo="Y",
                      segmentos=48, col=cv)]
    for ym_ in (-26.5, 73, 173, 273, 372):
        pecas.append(cilindro(_u("_munhao_cmd"), 46, 16, centro=(cx, ym_, zc), eixo="Y", segmentos=48, col=cv))  # < raio base
    for nome, ang, ycil, tipo, yv, bico in lista:
        pts = []
        for a, r in perfil_came():
            g = math.radians(bico + a)
            pts.append((cx + r * math.sin(g), zc + r * math.cos(g)))
        pecas.append(perfil_extrudado(_u("_came"), pts, 14, centro=(0, yv, 0), plano="XZ", col=cv))
    cmd = marca(juntar("Comando_Valvulas", pecas, col=cv))
    _no_eixo(cmd, (cx, 0, zc))
    girar_com(cmd, 0.5, virabrequim)
    cmd["valv_z"] = zc
    # --- engrenagens e corrente (entre o bloco e a tampa da distribuição) ----------------------------
    yc_ = y0 - 7                                       # plano da corrente: y de -60 a -52
    e_cmd = marca(engrenagem("Engrenagem_Comando", 42, 3, 8, centro=(cx, yc_, zc), eixo="Y", col=cv))
    girar_com(e_cmd, 0.5, virabrequim)
    cubo_c = marca(cilindro("Cubo_Comando", 40, 12, centro=(cx, yc_ + 8, zc), eixo="Y", col=cv))
    girar_com(cubo_c, 0.5, virabrequim)
    e_vir = marca(engrenagem("Engrenagem_Virabrequim", 21, 3, 8, centro=(cx, yc_, cz), eixo="Y", col=cv))
    vb = obj(virabrequim)
    bpy.context.view_layer.update()
    e_vir.parent = vb
    e_vir.matrix_parent_inverse = vb.matrix_world.inverted()
    r_cv, r_cc = 21 * 3 / 2 + 3, 42 * 3 / 2 + 3          # raio externo dos dentes
    fora_c = perfil_extrudado(_u("_corrente"), _envoltoria_circulos([((cx, cz), r_cv + 6), ((cx, zc), r_cc + 6)], 64), 8,
                              centro=(0, yc_, 0), plano="XZ", col=cv)
    boolean(fora_c, perfil_extrudado(_u("_corrente_in"), _envoltoria_circulos([((cx, cz), r_cv + 0.8),
                                                                             ((cx, zc), r_cc + 0.8)], 64), 10,
                                     centro=(0, yc_, 0), plano="XZ", col=cv))
    pinos = []
    caminho = _envoltoria_circulos([((cx, cz), r_cv + 3.4), ((cx, zc), r_cc + 3.4)], 64)
    acum, alvo_ = 0.0, 0.0
    for (xa, za), (xb, zb) in zip(caminho, caminho[1:] + caminho[:1]):
        seg = math.hypot(xb - xa, zb - za)
        while alvo_ <= acum + seg:
            t = (alvo_ - acum) / seg if seg else 0
            pinos.append(cilindro(_u("_pino_corr"), 3.6, 10, centro=(xa + (xb - xa) * t, yc_, za + (zb - za) * t),
                                  eixo="Y", segmentos=8, col=cv))
            alvo_ += 9.525                              # passo de corrente 3/8"
        acum += seg
    marca(juntar("Corrente_Distribuicao", [fora_c] + pinos, col=cv))
    # --- trem de válvulas -------------------------------------------------------------------------
    pedestais = []
    for nome, ang, ycil, tipo, yv, bico in lista:
        dentro = 1 if ang < 0 else -1
        C = Vector((cx, 0, zc))
        u = _direcao(ang)
        h0 = levante_tucho(bico, ang) + 0.4          # 0,4 mm de folga (não encosta no came)
        base = Vector((cx, yv, zc)) + u * h0
        # tucho: origem na face que encosta no came (malha de z = 0 até o comprimento)
        tc = juntar(f"Tucho_{nome}_{tipo}", [cilindro(_u("_tucho"), VALV["tucho_d"], VALV["tucho_comp"],
                                                      centro=(0, 0, VALV["tucho_comp"] / 2), segmentos=24, col=cv)], col=cv)
        tc.rotation_euler = (0, math.radians(ang), 0)
        tc.location = _vec_mm(base)
        # balancim: origem no pivô; braço da vareta para dentro, da válvula no centro
        piv = _ponto_banco(ang, yv, VALV["s_balancim"], dentro * VALV["piv_lado"], centro)
        bal = caixa(_u("_balancim"), VALV["push_lado"] + 6, 10, 8, col=cv)
        bal.data.transform(Matrix.Translation(_vec_mm((dentro * (VALV["push_lado"] / 2 - VALV["piv_lado"] + 0), 0, 0))))
        bal_b = esfera(_u("_bola_piv"), 12, centro=(0, 0, 0), segmentos=16, aneis=8, col=cv)
        bl = juntar(f"Balancim_{nome}_{tipo}", [bal, bal_b], col=cv)
        bl.rotation_euler = (0, math.radians(ang), 0)
        bl.location = _vec_mm(piv)
        # válvula (cabeça + haste + mola + prato): origem na ponta da haste
        sp, ss = VALV["s_ponta_valv"], VALV["s_sede"]
        vp = [cilindro(_u("_cab_valv"), 34, 3, centro=(0, 0, (ss - 1.5) - sp), segmentos=32, col=cv),
              cilindro(_u("_haste"), 7, sp - ss, centro=(0, 0, (ss + sp) / 2 - sp), segmentos=12, col=cv),
              cilindro(_u("_prato"), 22, 2, centro=(0, 0, -7), segmentos=24, col=cv)]
        for k in range(6):
            vp.append(torus(_u("_espira"), 21, 3, centro=(0, 0, -10 - 3.4 * k), segmentos=24, segmentos_tubo=6, col=cv))
        vl = juntar(f"Valvula_{nome}_{tipo}", vp, col=cv)
        vl.rotation_euler = (0, math.radians(ang), 0)
        vl.location = _vec_mm(_ponto_banco(ang, yv, sp, 0, centro))
        # vareta: origem embaixo (no copo do tucho), aponta para a ponta do balancim
        topo_t = base + u * (VALV["tucho_comp"] - 4)
        ponta_b = _ponto_banco(ang, yv, VALV["s_balancim"] - 4, dentro * VALV["push_lado"], centro)
        d_ = (ponta_b - topo_t)
        vt = juntar(f"Vareta_{nome}_{tipo}", [cilindro(_u("_vareta"), 8, d_.length, centro=(0, 0, d_.length / 2),
                                                       segmentos=12, col=cv)], col=cv)
        vt.rotation_euler = (0, math.atan2(d_.x, d_.z), 0)
        vt.location = _vec_mm(topo_t)
        # pedestal do balancim (fixo)
        pedestais.append(cilindro(_u("_pedestal"), 8, VALV["s_balancim"] - 9 - 277, col=cv))
        _no_banco(pedestais[-1], ang, yv, (277 + VALV["s_balancim"] - 9) / 2, dentro * VALV["piv_lado"], centro)
        for o, papel in ((tc, "tucho"), (bl, "balancim"), (vl, "valvula"), (vt, "vareta")):
            o["valv_papel"], o["valv_ang"], o["valv_y"], o["valv_bico"] = papel, ang, yv, bico
            o["valv_dentro"], o["valv_h0"] = dentro, h0
            marca(o)
    marca(juntar("Pedestais_Balancim", pedestais, col=cv))
    return feitas


def mancais_bomba_oleo_v8(col="Bloco", dentro_de="V8", centro=(0, 0, 150), raio_carcaca=95,
                          munhoes=(-26.5, 73, 173, 273, 372.6), ate_y=173):
    """Paredes dos MANCAIS (metade de cima, no bloco) e CAPAS de mancal com 2 parafusos cada (metade de
    baixo) + BOMBA DE ÓLEO presa na capa de trás, com o PESCADOR mergulhado no poço do cárter."""
    for o in [o for o in bpy.data.objects if o.get(_MARCA + "_mancal")]:
        apagar(o)
    cb = colecao(col, dentro_de)
    cx, cy, cz = centro
    zc = VALV["z_comando"]
    feitas = []

    def marca(o):
        o[_MARCA + "_mancal"] = True
        feitas.append(o.name)
        return o

    cima, capas, paraf = [], [], []
    for ym_ in munhoes:
        disco = cilindro(_u("_parede_mancal"), 2 * raio_carcaca, 18, centro=(cx, ym_, cz), eixo="Y", segmentos=64, col=cb)
        menos = [cilindro(_u("_furo_munhao"), 62, 24, centro=(cx, ym_, cz), eixo="Y", segmentos=64, col=cb),
                 cilindro(_u("_furo_cmd"), 66, 24, centro=(cx, ym_, zc), eixo="Y", segmentos=48, col=cb)]
        for ang in (-45, 45):                     # rebaixo onde os pistões descem (como nos blocos de verdade)
            for yy in (ym_ - 50, ym_ + 50, ym_):
                f_ = cilindro(_u("_alivio_pistao"), 90, 200, segmentos=48, col=cb)
                menos.append(_alinhar_ao_cilindro(f_, ang, yy, 160, centro))
        disco = _resolver(_u("_parede_m"), [disco], menos, cb)
        metade_baixo = disco.copy()
        metade_baixo.data = disco.data.copy()
        cb.objects.link(metade_baixo)
        boolean(disco, caixa(_u("_corta_baixo"), 300, 30, 200, centro=(cx, ym_, cz - 100 - 0.3), col=cb))
        boolean(metade_baixo, caixa(_u("_corta_cima"), 300, 30, 200, centro=(cx, ym_, cz + 100 + 0.3), col=cb))
        cima.append(disco)
        capas.append(metade_baixo)
        for sx in (-1, 1):
            pf = _parafuso(cb, 12, 7, centro=(sx * 62, ym_, cz - raio_carcaca - 3.9), eixo="Z")
            pf.rotation_euler = (math.pi, 0, 0)
            paraf.append(pf)
    marca(juntar("Mancais_Bloco", cima, col=cb))
    marca(juntar("Capas_Mancal", capas, col=cb))
    marca(juntar("Parafusos_Mancal", paraf, col=cb))
    yb = munhoes[-1]
    marca(juntar("Bomba_Oleo", [caixa(_u("_bomba_o"), 80, 36, 34, centro=(cx, yb, cz - raio_carcaca - 20), col=cb),
                                cilindro(_u("_eng_bomba"), 50, 30, centro=(cx + 25, yb, cz - raio_carcaca - 20), eixo="Y",
                                         col=cb)], col=cb))
    pesc = tubo_curvo(_u("_pescador"), [(cx, yb - 18, cz - raio_carcaca - 30), (cx, yb - 40, cz - raio_carcaca - 70),
                                         (cx, yb - 50, -38)], 18, col=cb)
    marca(juntar("Pescador_Oleo", [pesc, cilindro(_u("_tela"), 80, 6, centro=(cx, yb - 50, -42), segmentos=32, col=cb)],
                 col=cb))
    for n in ("Mancais_Bloco", "Capas_Mancal", "Parafusos_Mancal"):
        o = obj(n)
        dividir_frente_tras([o], ate_y, col_frente="Carcaca_Frente", dentro_de=dentro_de, sobrepostas=True)
        obj(n + "_Frente")[_MARCA + "_mancal"] = True
    return feitas


def injetores_v8(col="Admissao", dentro_de="V8", ys_a=(11, 111, 211, 311), ys_b=(35, 135, 235, 335),
                 centro=(0, 0, 150), angulo_banco=45, deck=222, altura_cabecote=55, largura=110):
    """Um BICO INJETOR por cilindro (entrando no duto de admissão) e uma FLAUTA de combustível por bancada."""
    for o in [o for o in bpy.data.objects if o.get(_MARCA + "_inj")]:
        apagar(o)
    ci = colecao(col, dentro_de)
    feitas = []
    bicos, flautas = [], []
    for ang, ys in ((-angulo_banco, ys_a), (angulo_banco, ys_b)):
        dentro = 1 if ang < 0 else -1
        lado = dentro * (largura / 2 + 30)
        for y in ys:
            b = cilindro(_u("_bico"), 14, 40, segmentos=24, col=ci)
            bicos.append(_no_banco(b, ang, y, 282, lado, centro))
            c_ = cilindro(_u("_conector"), 18, 12, segmentos=24, col=ci)
            bicos.append(_no_banco(c_, ang, y, 297, lado, centro))
        f = cilindro(_u("_flauta"), 16, (max(ys) + 30) - (min(ys) - 30), eixo="Y", segmentos=24, col=ci)
        flautas.append(_no_banco(f, ang, (max(ys) + min(ys)) / 2, 306, lado, centro))
    for n, pecas in (("Bicos_Injetores", bicos), ("Flautas_Combustivel", flautas)):
        o = juntar(n, pecas, col=ci)
        o[_MARCA + "_inj"] = True
        feitas.append(o.name)
    return feitas


def chamas_v8(col="Combustao", dentro_de="V8", ys_a=(11, 111, 211, 311), ys_b=(35, 135, 235, 335),
              centro=(0, 0, 150), angulo_banco=45, diametro=86):
    """Uma CHAMA por cilindro (clarão da explosão, entre o pistão e a câmara) + uma luz laranja.
    Brilho e altura são animados por anim3d.animar_valvulas_v8 (propriedade "chama" 0–1)."""
    for o in [o for o in bpy.data.objects if o.get(_MARCA + "_chama")]:
        if o.type == "MESH":
            apagar(o)
        else:
            bpy.data.objects.remove(o, do_unlink=True)
    cc = colecao(col, dentro_de)
    mat = bpy.data.materials.get("R_chama") or bpy.data.materials.new("R_chama")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    N = nt.nodes.new
    saida = N("ShaderNodeOutputMaterial")
    attr = N("ShaderNodeAttribute"); attr.attribute_type = "OBJECT"; attr.attribute_name = "chama"
    emis = N("ShaderNodeEmission"); emis.inputs["Strength"].default_value = 40.0
    cor = N("ShaderNodeValToRGB")
    cor.color_ramp.elements[0].color = (1.0, 0.25, 0.02, 1.0)
    cor.color_ramp.elements[1].color = (1.0, 0.85, 0.45, 1.0)
    nt.links.new(attr.outputs["Fac"], cor.inputs["Fac"])
    nt.links.new(cor.outputs["Color"], emis.inputs["Color"])
    transp = N("ShaderNodeBsdfTransparent")
    mix = N("ShaderNodeMixShader")
    nt.links.new(attr.outputs["Fac"], mix.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix.inputs[1])
    nt.links.new(emis.outputs["Emission"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], saida.inputs["Surface"])
    feitas = []
    for letra, ang, ys in (("A", -angulo_banco, ys_a), ("B", angulo_banco, ys_b)):
        for k, y in enumerate(ys, start=1):
            nome = f"{letra}{k}"
            me = bpy.data.meshes.new(f"Chama_{nome}")
            bm = bmesh.new()
            bmesh.ops.create_cone(bm, cap_ends=True, segments=32, radius1=mm(diametro / 2 - 2),
                                  radius2=mm(diametro / 2 - 2), depth=mm(1))
            bmesh.ops.translate(bm, vec=(0, 0, -mm(0.5)), verts=bm.verts)    # de 0 para baixo (local -Z)
            bm.to_mesh(me)
            bm.free()
            o = bpy.data.objects.new(f"Chama_{nome}", me)
            cc.objects.link(o)
            o.rotation_euler = (0, math.radians(ang), 0)
            o.location = _vec_mm(_ponto_banco(ang, y, VALV["s_sede"] - 1, 0, centro))
            o.data.materials.append(mat)
            o["chama"] = 0.0
            o["chama_cil"] = nome
            o[_MARCA + "_chama"] = True
            ld = bpy.data.lights.new(f"Luz_Chama_{nome}", "POINT")
            ld.energy, ld.color, ld.shadow_soft_size = 0.0, (1.0, 0.45, 0.1), 0.02
            lo = bpy.data.objects.new(f"Luz_Chama_{nome}", ld)
            cc.objects.link(lo)
            lo.location = _vec_mm(_ponto_banco(ang, y, VALV["s_sede"] - 20, 0, centro))
            lo["chama_cil"] = nome
            lo[_MARCA + "_chama"] = True
            feitas.append(o.name)
    return feitas


def oficina_biturbo_v8(conferir=True, salvar_arquivo=True, geometria_v2=True):
    """
    TUDO de uma vez no V8 já montado (receitas 7–9): escape para os turbos, periféricos (distribuidor,
    cabos, correia, alternador, bomba, arranque, filtro), radiador com ventoinha, câmbio com engrenagens,
    BITURBO na frente + intercooler, materiais, acabamento e a OFICINA com cavalete. Confere encostos
    (com polias, ventoinha, engrenagens e rotores girando) e salva. Pode rodar de novo: refaz sem duplicar.
    """
    import time
    t0 = time.time()
    if geometria_v2:
        print("[carcaça v2]", refazer_carcaca_v2())
    detalhes_v8(turbo=True)
    if geometria_v2:
        letreiro_tampas()
    for f in (perifericos_v8, radiador_v8, cambio_v8, turbos_v8, comando_valvulas_v8, mancais_bomba_oleo_v8,
              injetores_v8, chamas_v8):
        print(f"[{f.__name__}]", len(f()), "peças")
    print("[materiais]", sum(materiais_v8().values()), "peças")
    print("[acabamento]", acabamento_uniforme(), "peças")
    print("[oficina]", len(oficina()), "itens")
    if conferir:
        giram = set()
        for o in bpy.data.collections["V8"].all_objects:
            if o.type == "MESH" and ((o.animation_data and (o.animation_data.action or o.animation_data.drivers))
                                     or (o.parent and o.parent.name == "Virabrequim")):
                giram.add(o)
        # o trem de válvulas só fica certo depois de animado (anim3d.animar_valvulas_v8 confere ele)
        fixos = [o for o in bpy.data.collections["V8"].all_objects
                 if o.type == "MESH" and o not in giram and not o.get("valv_papel")]
        cena = bpy.context.scene
        encostos(list(giram), fixos, quadros=list(range(cena.frame_start, min(cena.frame_end, 48) + 1, 4)))
    if salvar_arquivo and bpy.data.filepath:
        salvar()
        print("salvo")
    print(f"[tempo] {time.time() - t0:.1f} s")


# ============================================================
# 11. AJUDA
# ============================================================
def ajuda():
    return f"""mcp3d {VERSAO} carregado. Medidas e posições em MILÍMETROS.
CRIAR   cilindro(nome, diametro, altura, centro, eixo) · tubo(nome, d_ext, d_int, altura, centro, eixo)
        caixa(nome, x, y, z, centro) · esfera(nome, d, centro) · torus(nome, d_central, d_tubo, centro, eixo)
        prisma_hexagonal(nome, entre_faces, altura, centro, eixo) · perfil_extrudado(nome, pontos, espessura, centro, plano)
        engrenagem(nome, dentes, modulo, espessura, furo, centro, eixo)
        posicoes_circulo(qtd, diametro, centro, plano)            (todas aceitam col="NomeDaColeção")
OPERAR  boolean(alvo, cortador, "DIFFERENCE"|"UNION"|"INTERSECT") · furo(alvo, d, prof, centro, eixo)
        juntar(nome, [objs]) · apagar(obj) · esconder(*nomes) · mostrar(*nomes)
        colecao(nome, dentro_de="V8") · mover_para_colecao(objs, nome, dentro_de)
POSIÇÃO posicionar(o, x, y, z) · mover(objs, dx, dy, dz) · girar(o, x, y, z graus) · origem_em(o, ponto)
ACABAR  material(nome, pronto="aluminio"|"aco_escuro"|...) · aplicar_material(objs, mat) · bevel(o, largura) · suavizar(o)
CONFERIR medidas(o) · relatorio(colecao_ou_lista) · conferir(o, x=, y=, z=) · distancia(a, b)
ARQUIVO arquivo_aberto() · ja_esta_aberto(caminho) · salvar() · enquadrar_camera(alvos) · motor_render("EEVEE")
MOTOR   pistao_completo(prefixo, col) · biela_completa(nome, col) · virabrequim(nome, col, angulos_moentes)
        centros_moentes(angulos, curso, passo, comp_moente, centro) · esconder_colecao(nome)
        montar_cilindro(pecas_pistao, biela, centro_moente, angulo_cilindro, centro_virabrequim)  (ver receita 7)
CARCAÇA bloco_motor_v(col, ys_a, ys_b) · cabecotes_v(col, ys_a, ys_b) · carter(col, ys_a, ys_b)
RENDER  acabamento_render_v8() · detalhes_v8() · materiais_v8() · material_render(tipo) · acabamento_uniforme() · estudio() · tubo_curvo(nome, pontos, d)  (receita 9)
OFICINA oficina_biturbo_v8() · perifericos_v8() · radiador_v8() · cambio_v8() · turbos_v8() · oficina() · girar_com(obj, razao)  (receita 10)
        dividir_frente_tras(alvos, ate_y) · encostos(moveis, fixos, quadros)  (ver receita 8)"""
