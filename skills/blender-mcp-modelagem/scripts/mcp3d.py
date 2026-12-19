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

VERSAO = "2.0"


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
    """Pega (ou cria) uma coleção. Com dentro_de="Motor", ela fica DENTRO da coleção Motor (subpasta)."""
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
        colecao(nome, dentro_de="Motor") · mover_para_colecao(objs, nome, dentro_de)
POSIÇÃO posicionar(o, x, y, z) · mover(objs, dx, dy, dz) · girar(o, x, y, z graus) · origem_em(o, ponto)
ACABAR  material(nome, pronto="aluminio"|"aco_escuro"|...) · aplicar_material(objs, mat) · bevel(o, largura) · suavizar(o)
CONFERIR medidas(o) · relatorio(colecao_ou_lista) · conferir(o, x=, y=, z=) · distancia(a, b)
ARQUIVO arquivo_aberto() · ja_esta_aberto(caminho) · salvar() · enquadrar_camera(alvos) · motor_render("EEVEE")
MOTOR   pistao_completo(prefixo, col) · biela_completa(nome, col) · virabrequim(nome, col, angulos_moentes)
        centros_moentes(angulos, curso, passo, comp_moente, centro) · esconder_colecao(nome)
        montar_cilindro(pecas_pistao, biela, centro_moente, angulo_cilindro, centro_virabrequim)  (ver receita 7)
CARCAÇA bloco_motor_v(col, ys_a, ys_b) · cabecotes_v(col, ys_a, ys_b) · carter(col, ys_a, ys_b)
        dividir_frente_tras(alvos, ate_y) · encostos(moveis, fixos, quadros)  (ver receita 8)"""
