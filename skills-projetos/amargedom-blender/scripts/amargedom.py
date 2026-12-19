# -*- coding: utf-8 -*-
"""
amargedom.py — constrói no Blender a limusine fictícia AMARGEDOM e a rua à noite.

Tudo em METROS (unidade normal do Blender). Eixos:
  +Y = frente do carro · +X = lado direito do carro · +Z = para cima · chão em Z = 0

Uso (dentro do Blender, pelo MCP):
    import importlib.util, os
    p = os.path.expanduser("~/.claude/skills/amargedom-blender/scripts/amargedom.py")
    spec = importlib.util.spec_from_file_location("amargedom", p)
    a = importlib.util.module_from_spec(spec); spec.loader.exec_module(a)
    print(a.construir())            # carro + rua + luz/câmera, e salva o .blend

Cada etapa também pode ser chamada sozinha (a.carroceria(), a.rodas(), ...).
Rodar de novo uma etapa APAGA só a coleção dela e refaz — nada mais é tocado.
"""
import math
import bpy
import bmesh
from mathutils import Vector

VERSAO = "1.3"

# ============================================================
# 1. MEDIDAS (mude aqui e rode a etapa de novo)
# ============================================================
P = {
    "comprimento": 6.50,     # m
    "largura": 2.40,         # m (carroceria de baixo)
    "altura": 1.50,          # m (teto)
    "entre_eixos": 4.30,     # m
    "vao_livre": 0.06,       # m (rebaixado)
    "linha_cintura": 1.05,   # m (altura do capô / porta-malas)
    "largura_cabine": 2.16,  # m (parte dos vidros, um pouco mais estreita)
    "raio_roda": 0.375,      # m (pneu inteiro)
    "largura_pneu": 0.26,    # m
    "raio_arco": 0.405,      # m (recorte do para-lama; pouco maior que o pneu = pneu "entrando")
    "nome": "AMARGEDOM",
}

# fresta da frente da porta dianteira, fresta do meio (onde as portas se encontram), dobradiça da suicida
Y_PORTA = (1.13, -0.22, -1.05)

COLECOES = {
    1: "AMARGEDOM_Carroceria",
    2: "AMARGEDOM_Frente",
    3: "AMARGEDOM_Rodas",
    4: "AMARGEDOM_Turbos",
    6: "Rua",
    7: "Luz_Camera",
}


# ============================================================
# 2. AJUDANTES
# ============================================================
def colecao(nome, limpar=False):
    """Pega/cria a coleção (dentro da cena). limpar=True apaga só os objetos DELA."""
    cena = bpy.context.scene
    col = bpy.data.collections.get(nome)
    if col is None:
        col = bpy.data.collections.new(nome)
    if col.name not in cena.collection.children:
        cena.collection.children.link(col)
    if limpar:
        for o in list(col.objects):
            dados = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            if dados is not None and getattr(dados, "users", 1) == 0:
                if isinstance(dados, bpy.types.Mesh):
                    bpy.data.meshes.remove(dados)
                elif isinstance(dados, bpy.types.Curve):
                    bpy.data.curves.remove(dados)
                elif isinstance(dados, bpy.types.Light):
                    bpy.data.lights.remove(dados)
                elif isinstance(dados, bpy.types.Camera):
                    bpy.data.cameras.remove(dados)
    return col


def _obj(nome, malha, col, mat=None, loc=(0, 0, 0), pai=None):
    o = bpy.data.objects.new(nome, malha)
    o.location = loc
    col.objects.link(o)
    if mat is not None:
        if isinstance(mat, (list, tuple)):
            for m in mat:
                o.data.materials.append(m)
        else:
            o.data.materials.append(mat)
    if pai is not None:
        o.parent = pai
    return o


def _suave(malha, angulo=35):
    """Sombreamento suave por ângulo (Blender 4.1+ e 5.x)."""
    try:
        for f in malha.polygons:
            f.use_smooth = True
        malha.set_sharp_from_angle(angle=math.radians(angulo))
    except Exception:  # noqa: BLE001
        pass


def bevel(o, largura=0.008, segmentos=2, angulo=30):
    m = o.modifiers.new("Bevel", "BEVEL")
    m.width = largura
    m.segments = segmentos
    m.limit_method = "ANGLE"
    m.angle_limit = math.radians(angulo)
    m.harden_normals = False
    return m


def caixa(nome, tam, centro, col, mat, bev=0.0, pai=None):
    """Caixa com tamanho (x, y, z) em metros, centrada em 'centro'."""
    me = bpy.data.meshes.new(nome)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * tam[0], v.co.y * tam[1], v.co.z * tam[2]))
    bm.to_mesh(me)
    bm.free()
    o = _obj(nome, me, col, mat, centro, pai)
    if bev > 0:
        bevel(o, bev, 2)
    return o


def cilindro(nome, raio, compr, centro, eixo, col, mat, lados=32, pai=None, raio2=None):
    """Cilindro (ou cone, com raio2) deitado no 'eixo' X, Y ou Z."""
    me = bpy.data.meshes.new(nome)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=lados, radius1=raio,
                          radius2=raio if raio2 is None else raio2, depth=compr)
    rot = {"X": (0, math.pi / 2, 0), "Y": (math.pi / 2, 0, 0), "Z": (0, 0, 0)}[eixo]
    from mathutils import Euler
    mat_rot = Euler(rot).to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=mat_rot, verts=bm.verts)
    bm.to_mesh(me)
    bm.free()
    _suave(me, 40)
    return _obj(nome, me, col, mat, centro, pai)


def toro(nome, R, r, centro, eixo, col, mat, seg=48, seg_menor=16, escala_axial=1.0, pai=None):
    """Toro (rosca) com o furo no 'eixo'. escala_axial achata/estica na direção do eixo."""
    me = bpy.data.meshes.new(nome)
    bm = bmesh.new()
    aneis = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        anel = []
        for j in range(seg_menor):
            b = 2 * math.pi * j / seg_menor
            rad = R + r * math.cos(b)
            ax = r * math.sin(b) * escala_axial
            u, w = rad * math.cos(a), rad * math.sin(a)
            co = {"X": (ax, u, w), "Y": (u, ax, w), "Z": (u, w, ax)}[eixo]
            anel.append(bm.verts.new(co))
        aneis.append(anel)
    for i in range(seg):
        a1, a2 = aneis[i], aneis[(i + 1) % seg]
        for j in range(seg_menor):
            bm.faces.new((a1[j], a2[j], a2[(j + 1) % seg_menor], a1[(j + 1) % seg_menor]))
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    _suave(me, 80)
    return _obj(nome, me, col, mat, centro, pai)


def perfil_extrudado(nome, pontos_yz, x0, x1, col, mat, bev=0.0, pai=None, centro=(0, 0, 0)):
    """
    Desenha um polígono no plano YZ (vista de lado) e estica de x0 até x1.
    É assim que se faz carroceria: perfil lateral → extrusão na largura.
    """
    me = bpy.data.meshes.new(nome)
    bm = bmesh.new()
    a = [bm.verts.new((x0, y, z)) for (y, z) in pontos_yz]
    b = [bm.verts.new((x1, y, z)) for (y, z) in pontos_yz]
    n = len(pontos_yz)
    bm.faces.new(a)
    bm.faces.new(list(reversed(b)))
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    o = _obj(nome, me, col, mat, centro, pai)
    if bev > 0:
        bevel(o, bev, 2)
    return o


def placa(nome, pontos, col, mat, pai=None):
    """Uma face só, com pontos 3D (vidros e telas)."""
    me = bpy.data.meshes.new(nome)
    bm = bmesh.new()
    vs = [bm.verts.new(p) for p in pontos]
    bm.faces.new(vs)
    bm.to_mesh(me)
    bm.free()
    return _obj(nome, me, col, mat, (0, 0, 0), pai)


def prisma_afunilado(nome, pontos_yz, wfun, col, mat, bev=0.0, lado=0, off0=0.0, off1=0.0, pai=None):
    """
    Como perfil_extrudado, mas a largura muda com a altura: x = ±wfun(z).
    lado=0 → peça inteira (de -w a +w, ex.: cabine com "tumblehome", mais estreita em cima).
    lado=±1 → chapa fina só de um lado, de w+off0 até w+off1 (vidros e molduras inclinados).
    """
    me = bpy.data.meshes.new(nome)
    bm = bmesh.new()
    if lado == 0:
        xa = [-wfun(z) for _, z in pontos_yz]
        xb = [wfun(z) for _, z in pontos_yz]
    else:
        xa = [lado * (wfun(z) + off0) for _, z in pontos_yz]
        xb = [lado * (wfun(z) + off1) for _, z in pontos_yz]
    a = [bm.verts.new((x, y, z)) for x, (y, z) in zip(xa, pontos_yz)]
    b = [bm.verts.new((x, y, z)) for x, (y, z) in zip(xb, pontos_yz)]
    n = len(pontos_yz)
    bm.faces.new(a)
    bm.faces.new(list(reversed(b)))
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    o = _obj(nome, me, col, mat, (0, 0, 0), pai)
    if bev > 0:
        bevel(o, bev, 3)
    return o


def prisma_xz(nome, pontos_xz, y0, y1, col, mat, bev=0.0):
    """Polígono visto de FRENTE (plano XZ) esticado de y0 até y1 (ex.: topo da grade em frontão)."""
    me = bpy.data.meshes.new(nome)
    bm = bmesh.new()
    a = [bm.verts.new((x, y0, z)) for x, z in pontos_xz]
    b = [bm.verts.new((x, y1, z)) for x, z in pontos_xz]
    n = len(pontos_xz)
    bm.faces.new(a)
    bm.faces.new(list(reversed(b)))
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    o = _obj(nome, me, col, mat)
    if bev > 0:
        bevel(o, bev, 3)
    return o


def aba_paralama(nome, yc, zc, r, z_corte, x_lado, s, col, mat, passos=28):
    """
    Para-lama ESCULPIDO: um perfil (seção) varrido ao longo do arco da roda.
    A seção sai da lataria, faz uma "barriga" para fora e volta inclinada — como nas referências.
    """
    secao = [(0.0, -0.02), (0.0, 0.050), (0.02, 0.072), (0.07, 0.068), (0.13, 0.035), (0.18, -0.005)]
    dz = z_corte - zc
    a0 = math.pi - math.asin(dz / r)
    a1 = math.asin(dz / r)
    me = bpy.data.meshes.new(nome)
    bm = bmesh.new()
    aneis = []
    for i in range(passos + 1):
        t = a0 + (a1 - a0) * i / passos
        c, sn = math.cos(t), math.sin(t)
        anel = []
        for dr, dx in secao:
            rr = r + dr
            z = max(zc + rr * sn, z_corte - 0.01)
            anel.append(bm.verts.new((s * (x_lado + dx), yc + rr * c, z)))
        aneis.append(anel)
    k = len(secao)
    for i in range(passos):
        for j in range(k):
            jj = (j + 1) % k
            bm.faces.new((aneis[i][j], aneis[i][jj], aneis[i + 1][jj], aneis[i + 1][j]))
    bm.faces.new(aneis[0])
    bm.faces.new(list(reversed(aneis[-1])))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    _suave(me, 50)
    return _obj(nome, me, col, mat)


def texto(nome, corpo, tamanho, centro, rot, col, mat, espessura=0.006):
    """Letras de verdade (malha), centralizadas."""
    cu = bpy.data.curves.new(nome + "_txt", "FONT")
    cu.body = corpo
    cu.size = tamanho
    cu.extrude = espessura
    cu.align_x = "CENTER"
    cu.align_y = "CENTER"
    tmp = bpy.data.objects.new(nome + "_tmp", cu)
    col.objects.link(tmp)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
    bpy.data.objects.remove(tmp, do_unlink=True)
    bpy.data.curves.remove(cu)
    o = _obj(nome, me, col, mat, centro)
    o.rotation_euler = rot
    return o


def _arco(yc, zc, r, z_corte, passos=18, sentido=1):
    """Pontos do arco de roda (parte de cima do círculo) entre os cortes no nível z_corte."""
    dz = z_corte - zc
    if abs(dz) >= r:
        return []
    a = math.asin(dz / r)                 # ângulo do ponto de corte (negativo: abaixo do centro)
    a_ini, a_fim = math.pi - a, a         # da esquerda (traseira) passando por cima até a direita
    pts = []
    for i in range(passos + 1):
        t = a_ini + (a_fim - a_ini) * i / passos
        pts.append((yc + r * math.cos(t), zc + r * math.sin(t)))
    return pts if sentido > 0 else list(reversed(pts))


# ============================================================
# 3. MATERIAIS
# ============================================================
def _principled(nome):
    m = bpy.data.materials.get(nome)
    if m is None:
        m = bpy.data.materials.new(nome)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (-300, 0)
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    return m, bsdf, nt


def _por(bsdf, nome, valor):
    s = bsdf.inputs.get(nome)
    if s is not None:
        s.default_value = valor


def materiais():
    M = {}

    m, b, _ = _principled("AMG_Pintura_Preta")
    _por(b, "Base Color", (0.006, 0.006, 0.007, 1)); _por(b, "Metallic", 0.0); _por(b, "Roughness", 0.25)
    _por(b, "Coat Weight", 1.0); _por(b, "Coat Roughness", 0.03)
    M["pintura"] = m

    m, b, _ = _principled("AMG_Cromo")
    _por(b, "Base Color", (0.92, 0.92, 0.94, 1)); _por(b, "Metallic", 1.0); _por(b, "Roughness", 0.07)
    M["cromo"] = m

    m, b, _ = _principled("AMG_Preto_Fosco")
    _por(b, "Base Color", (0.012, 0.012, 0.014, 1)); _por(b, "Metallic", 0.4); _por(b, "Roughness", 0.55)
    M["fosco"] = m

    m, b, nt = _principled("AMG_Tela")       # malha das entradas de ar (furinhos feitos no shader)
    _por(b, "Base Color", (0.03, 0.03, 0.033, 1)); _por(b, "Metallic", 0.8); _por(b, "Roughness", 0.4)
    coord = nt.nodes.new("ShaderNodeTexCoord")
    tij = nt.nodes.new("ShaderNodeTexBrick")
    tij.inputs["Scale"].default_value = 60
    tij.inputs["Mortar Size"].default_value = 0.25
    tij.inputs["Color1"].default_value = (0.05, 0.05, 0.055, 1)
    tij.inputs["Color2"].default_value = (0.03, 0.03, 0.035, 1)
    tij.inputs["Mortar"].default_value = (0.0, 0.0, 0.0, 1)
    nt.links.new(coord.outputs["Object"], tij.inputs["Vector"])
    nt.links.new(tij.outputs["Color"], b.inputs["Base Color"])
    M["tela"] = m

    m, b, _ = _principled("AMG_Vidro")
    _por(b, "Base Color", (0.01, 0.012, 0.015, 1)); _por(b, "Metallic", 0.0); _por(b, "Roughness", 0.02)
    _por(b, "Coat Weight", 1.0)
    M["vidro"] = m

    # pneu: borracha + faixa branca em material separado (as faces da faixa recebem o 2º material;
    # assim a faixa sai também no .glb do jogo — shader com nós não é exportado)
    m, b, _ = _principled("AMG_Pneu")
    _por(b, "Base Color", (0.012, 0.012, 0.012, 1)); _por(b, "Roughness", 0.75)
    M["pneu"] = m
    m, b, _ = _principled("AMG_Faixa_Branca")
    _por(b, "Base Color", (0.82, 0.82, 0.80, 1)); _por(b, "Roughness", 0.6)
    M["faixa"] = m

    def emissao(chave, nome, cor, forca):
        mm, bb, _ = _principled(nome)
        _por(bb, "Base Color", (0.02, 0.02, 0.02, 1))
        _por(bb, "Emission Color", cor); _por(bb, "Emission Strength", forca)
        M[chave] = mm

    emissao("led", "AMG_LED_Branco", (0.85, 0.92, 1.0, 1), 40.0)
    emissao("turbo_azul", "AMG_Turbo_Azul", (0.15, 0.45, 1.0, 1), 6.0)
    emissao("lanterna", "AMG_Lanterna", (1.0, 0.03, 0.02, 1), 8.0)
    emissao("seta", "AMG_Seta", (1.0, 0.45, 0.02, 1), 2.0)
    emissao("janela_casa", "AMG_Janela_Casa", (1.0, 0.70, 0.40, 1), 3.0)

    m, b, _ = _principled("AMG_Farol_Lente")
    _por(b, "Base Color", (0.7, 0.75, 0.8, 1)); _por(b, "Metallic", 1.0); _por(b, "Roughness", 0.15)
    M["refletor"] = m
    return M


# ============================================================
# 4. ETAPA 1 — CARROCERIA (perfil lateral extrudado)
# ============================================================
def carroceria():
    M = materiais()
    col = colecao(COLECOES[1], limpar=True)
    L = P["comprimento"] / 2            # 3,25
    W = P["largura"] / 2                # 1,20
    zb = P["vao_livre"]                 # fundo
    zc = P["linha_cintura"]             # capô
    ee = P["entre_eixos"] / 2           # eixo em ±2,15
    rz = P["raio_roda"]
    ra = P["raio_arco"]

    # --- corpo de baixo: perfil com os arcos das rodas ---
    perfil = [(L - 0.10, zb), (L, zb + 0.16), (L, zc - 0.10), (L - 0.08, zc),
              (-L + 0.08, zc), (-L, zc - 0.07), (-L, zb + 0.16), (-L + 0.10, zb)]
    perfil += _arco(-ee, rz, ra, zb)    # arco traseiro (de trás para a frente, por cima)
    perfil += _arco(+ee, rz, ra, zb)    # arco dianteiro
    corpo = perfil_extrudado("Corpo", perfil, -W, W, col, M["pintura"])
    bevel(corpo, 0.028, 4, 30)                # quinas bem arredondadas (lataria "esculpida")

    # --- cabine (parte dos vidros), um pouco mais estreita ---
    Wc = P["largura_cabine"] / 2
    zt = P["altura"]
    cab = [(1.20, zc - 0.01), (0.55, zt - 0.02), (0.50, zt), (-1.80, zt), (-1.85, zt - 0.02), (-2.30, zc - 0.01)]

    def wcab(z):
        """Largura (metade) da cabine na altura z: fecha 10 cm até o teto ("tumblehome")."""
        t = max(0.0, min(1.0, (z - zc) / (zt - zc)))
        return Wc - 0.10 * t

    prisma_afunilado("Cabine", cab, wcab, col, M["pintura"], bev=0.03)

    # --- para-lamas ESCULPIDOS (seção varrida em volta de cada arco, dos dois lados) ---
    for yc, nome in ((ee, "D"), (-ee, "T")):
        for s, lado in ((1, "Dir"), (-1, "Esq")):
            aba_paralama(f"ParaLama_{nome}_{lado}", yc, rz, ra, zb + 0.02, W, s, col, M["pintura"])

    # --- capô com o centro levantado e friso cromado no meio (estilo luxo britânico) ---
    caixa("Capo_Centro", (0.74, L - 1.36, 0.024), (0, (L + 1.34) / 2 - 0.02, zc + 0.010), col, M["pintura"], 0.011)
    caixa("Capo_Friso", (0.018, L - 1.40, 0.008), (0, (L + 1.34) / 2 - 0.02, zc + 0.024), col, M["cromo"], 0.003)
    # porta-malas com a tampa levemente levantada
    caixa("PortaMalas_Tampa", (W * 2 - 0.36, L - 2.47, 0.016), (0, -(L + 2.45) / 2, zc + 0.006), col, M["pintura"], 0.007)

    # --- vinco do ombro (lateral esculpida, cor do carro) nas partes fixas ---
    zv = 0.80
    for s, lado in ((1, "Dir"), (-1, "Esq")):
        for k, (ya, yb) in enumerate(((L - 0.12, ee + 0.40), (-ee - 0.40, -L + 0.12), (Y_PORTA[2] - 0.005, -ee + 0.40))):
            caixa(f"Vinco_{lado}_{k}", (0.016, abs(ya - yb), 0.04), (s * (W + 0.004), (ya + yb) / 2, zv), col, M["pintura"], 0.007)

    # --- vidros laterais: 3 por lado, com moldura cromada ---
    janelas = [
        [(1.01, 1.12), (0.57, 1.42), (-0.17, 1.42), (-0.17, 1.12)],
        [(-0.27, 1.12), (-0.27, 1.42), (-1.00, 1.42), (-1.00, 1.12)],
        [(-1.10, 1.12), (-1.10, 1.42), (-1.80, 1.42), (-2.12, 1.12)],
    ]

    def inflar(pts, d):
        cy = sum(p[0] for p in pts) / len(pts)
        cz = sum(p[1] for p in pts) / len(pts)
        out = []
        for y, z in pts:
            vy, vz = y - cy, z - cz
            n = math.hypot(vy, vz) or 1
            out.append((y + vy / n * d, z + vz / n * d))
        return out

    # --- PORTAS DE VERDADE (peças separadas com dobradiça) ---
    # Por lado: porta da FRENTE (dobradiça na frente) + porta SUICIDA (dobradiça atrás, abre
    # ao contrário); as duas se encontram na fresta do meio, com as maçanetas juntas ("coach doors").
    # A 3ª janela é lateral fixa (limusine).
    z_porta0, z_porta1 = 0.17, zc - 0.004          # de cima do friso da saia até a linha de cintura
    folga = 0.002                                 # metade da fresta de 4 mm
    portas_def = {                                # nome: (y da frente, y de trás, y da dobradiça, janela)
        "Frente": (Y_PORTA[0], Y_PORTA[1], Y_PORTA[0], 1),
        "Suicida": (Y_PORTA[1], Y_PORTA[2], Y_PORTA[2], 2),
    }

    def inv_pivo(pv):
        from mathutils import Matrix
        return Matrix.Translation(pv.location).inverted()

    def prender(o, pv):
        o.parent = pv
        o.matrix_parent_inverse = inv_pivo(pv)

    for s, lado in ((1, "Dir"), (-1, "Esq")):
        for tipo, (yf, yt, yd, jan) in portas_def.items():
            pv = bpy.data.objects.new(f"Dobradica_{tipo}_{lado}", None)
            pv.empty_display_type = "SINGLE_ARROW"
            pv.empty_display_size = 0.3
            pv.location = (s * (W + 0.004), yd, 0.0)
            col.objects.link(pv)
            # chapa da porta (sai 4 mm da lateral), um pouco para dentro da lataria
            x0, x1 = sorted((s * (W - 0.03), s * (W + 0.004)))
            ret = [(yf - folga, z_porta0), (yf - folga, z_porta1), (yt + folga, z_porta1), (yt + folga, z_porta0)]
            porta = perfil_extrudado(f"Porta_{tipo}_{lado}", ret, x0, x1, col, M["pintura"], bev=0.004)
            prender(porta, pv)
            # vão escuro atrás da porta (só aparece com ela aberta)
            vx0, vx1 = sorted((s * (W + 0.0003), s * (W + 0.0013)))
            vao = perfil_extrudado(f"Vao_Porta_{tipo}_{lado}", [(yf - 0.03, z_porta0 + 0.03), (yf - 0.03, z_porta1 - 0.03),
                                   (yt + 0.03, z_porta1 - 0.03), (yt + 0.03, z_porta0 + 0.03)], vx0, vx1, col, M["fosco"])
            # janela da porta: moldura + vidro vão junto com ela
            j = janelas[jan - 1]
            prender(prisma_afunilado(f"Moldura_{lado}_{jan}", inflar(j, 0.025), wcab, col, M["cromo"], 0, s, 0.001, 0.006), pv)
            prender(prisma_afunilado(f"Vidro_{lado}_{jan}", j, wcab, col, M["vidro"], 0, s, 0.006, 0.010), pv)
            prisma_afunilado(f"Vao_Janela_{lado}_{jan}", j, wcab, col, M["fosco"], 0, s, 0.0002, 0.0009)
            # vinco do ombro também na porta (vai junto quando abre)
            prender(caixa(f"Vinco_Porta_{tipo}_{lado}", (0.016, (yf - yt) - 0.012, 0.04),
                          (s * (W + 0.008), (yf + yt) / 2, 0.80), col, M["pintura"], 0.007), pv)
            # friso da cintura e maçaneta (perto da fresta do meio) vão na porta
            prender(caixa(f"Friso_Porta_{tipo}_{lado}", (0.02, (yf - yt) - 0.01, 0.022),
                          (s * (W + 0.012), (yf + yt) / 2, zc - 0.035), col, M["cromo"], 0.005), pv)
            y_mac = Y_PORTA[1] + (0.12 if tipo == "Frente" else -0.12)
            prender(caixa(f"Macaneta_{tipo}_{lado}", (0.03, 0.16, 0.025), (s * (W + 0.016), y_mac, zc - 0.13),
                          col, M["cromo"], 0.008), pv)
        # 3ª janela: fixa
        j = janelas[2]
        prisma_afunilado(f"Moldura_{lado}_3", inflar(j, 0.025), wcab, col, M["cromo"], 0, s, 0.001, 0.006)
        prisma_afunilado(f"Vidro_{lado}_3", j, wcab, col, M["vidro"], 0, s, 0.006, 0.010)

    # --- para-brisa e vidro traseiro (placas no plano inclinado, levemente para fora) ---
    def placa_inclinada(nome, y0, z0, y1, z1, recuo, folga, mat):
        xb, xt = wcab(z0) - recuo, wcab(z1) - recuo
        dy, dz = y1 - y0, z1 - z0
        n = math.hypot(dy, dz)
        ny, nz = dz / n, -dy / n          # normal do plano inclinado
        if (y0 + y1) / 2 * ny < 0:        # garante a normal apontando para fora
            ny, nz = -ny, -nz
        off = (ny * folga, nz * folga)
        pts = [(-xb, y0 + off[0], z0 + off[1]), (xb, y0 + off[0], z0 + off[1]),
               (xt, y1 + off[0], z1 + off[1]), (-xt, y1 + off[0], z1 + off[1])]
        return placa(nome, pts, col, mat)

    placa_inclinada("Moldura_ParaBrisa", 1.17, 1.07, 0.56, 1.475, 0.05, 0.004, M["cromo"])
    placa_inclinada("ParaBrisa", 1.14, 1.09, 0.59, 1.455, 0.09, 0.007, M["vidro"])
    placa_inclinada("Moldura_Traseiro", -2.27, 1.07, -1.86, 1.475, 0.05, 0.004, M["cromo"])
    placa_inclinada("Vidro_Traseiro", -2.24, 1.09, -1.88, 1.455, 0.11, 0.007, M["vidro"])

    # --- frestas das portas (4 mm) e maçanetas ---
    for s, lado in ((1, "Dir"), (-1, "Esq")):
        x = s * (W + 0.0015)
        for k, y in enumerate(Y_PORTA):
            caixa(f"Fresta_{lado}_{k}", (0.003, 0.004, z_porta1 - z_porta0), (x, y, (z_porta0 + z_porta1) / 2), col, M["fosco"])
        # frisos cromados: cintura (só nas partes fixas; nas portas o friso vai junto) e saia
        yfr0, yfr1 = Y_PORTA[0] + 0.005, L - 0.125
        caixa(f"Friso_Cintura_Frente_{lado}", (0.02, yfr1 - yfr0, 0.022), (s * (W + 0.008), (yfr0 + yfr1) / 2, zc - 0.035), col, M["cromo"], 0.005)
        ytr0, ytr1 = -L + 0.125, Y_PORTA[2] - 0.005
        caixa(f"Friso_Cintura_Tras_{lado}", (0.02, ytr1 - ytr0, 0.022), (s * (W + 0.008), (ytr0 + ytr1) / 2, zc - 0.035), col, M["cromo"], 0.005)
        caixa(f"Friso_Saia_{lado}", (0.025, ee * 2 - 2 * ra - 0.06, 0.05), (s * (W + 0.010), 0, zb + 0.10), col, M["cromo"], 0.008)
        # retrovisor
        caixa(f"Retrovisor_{lado}", (0.07, 0.10, 0.12), (s * (Wc + 0.17), 1.00, 1.20), col, M["cromo"], 0.025)
        caixa(f"Haste_Retrovisor_{lado}", (0.16, 0.03, 0.02), (s * (Wc + 0.09), 1.00, 1.17), col, M["cromo"], 0.005)

    # fresta do capô e do porta-malas (por cima)
    caixa("Fresta_Capo", (W * 2 - 0.20, 0.004, 0.003), (0, 1.32, zc + 0.0015), col, M["fosco"])
    caixa("Fresta_PortaMalas", (W * 2 - 0.20, 0.004, 0.003), (0, -2.45, zc + 0.0015), col, M["fosco"])

    # --- traseira: lanternas, para-choque e o nome ---
    for s in (1, -1):
        caixa(f"Lanterna_Moldura_{s:+d}", (0.22, 0.03, 0.56), (s * (W - 0.13), -L - 0.008, 0.70), col, M["cromo"], 0.012)
        caixa(f"Lanterna_{s:+d}", (0.17, 0.03, 0.50), (s * (W - 0.13), -L - 0.02, 0.70), col, M["lanterna"], 0.01)
    caixa("ParaChoque_Tras", (W * 2 + 0.04, 0.12, 0.14), (0, -L - 0.03, zb + 0.24), col, M["cromo"], 0.02)
    texto("Nome_Traseira", P["nome"], 0.09, (0, -L - 0.006, zc - 0.10), (math.radians(90), 0, 0), col, M["cromo"])

    return relatorio(col)


# ============================================================
# 5. ETAPA 2 — FRENTE (grade, ornamento original, faróis, para-choque)
# ============================================================
def frente():
    M = materiais()
    col = colecao(COLECOES[2], limpar=True)
    L = P["comprimento"] / 2
    W = P["largura"] / 2
    zc = P["linha_cintura"]
    yf = L                                     # face da frente

    # --- "cápsulas" dos faróis: a frente dos para-lamas avança e é arredondada ---
    yf_pod = L + 0.08
    for s, lado in ((1, "Dir"), (-1, "Esq")):
        caixa(f"Paralama_Frontal_{lado}", (W - 0.36, 0.24, 0.44), (s * (0.36 + (W - 0.36) / 2), L - 0.04, 0.80),
              col, M["pintura"], 0.045)

    # --- grade: moldura grossa + aletas verticais finas + fundo preto ---
    gl, gz0, gz1 = 0.60, 0.48, zc + 0.06       # largura, base e topo (topo passa um pouco do capô)
    gh = gz1 - gz0
    gzc = (gz0 + gz1) / 2
    prof = 0.12
    yc = yf + prof / 2 - 0.02
    e = 0.045                                  # espessura da moldura
    caixa("Grade_Fundo", (gl - 0.02, 0.10, gh - 0.02), (0, yf + 0.0, gzc), col, M["fosco"])
    # topo em FRONTÃO (bico no meio, como as grades clássicas)
    prisma_xz("Grade_Moldura_Topo", [(-gl / 2 - 0.02, gz1 - 0.075), (gl / 2 + 0.02, gz1 - 0.075), (gl / 2 + 0.02, gz1 - 0.02),
                                     (0.0, gz1 + 0.025), (-gl / 2 - 0.02, gz1 - 0.02)],
              yc - prof / 2 - 0.01, yc + prof / 2 + 0.01, col, M["cromo"], 0.008)
    caixa("Grade_Moldura_Base", (gl, prof, e), (0, yc, gz0 + e / 2), col, M["cromo"], 0.01)
    for s in (1, -1):
        caixa(f"Grade_Moldura_Lado_{s:+d}", (e, prof, gh), (s * (gl / 2 - e / 2), yc, gzc), col, M["cromo"], 0.01)
    n_aletas = 21
    for i in range(n_aletas):
        x = -gl / 2 + e + (gl - 2 * e) * (i + 0.5) / n_aletas
        caixa(f"Grade_Aleta_{i:02d}", (0.008, prof - 0.03, gh - 2.6 * e), (x, yc - 0.01, gzc - e * 0.3), col, M["cromo"], 0.002)
    texto("Grade_Logo_A", "A", 0.06, (0, yc + prof / 2 + 0.013, gz1 - 0.045), (math.radians(90), 0, math.pi), col, M["fosco"], 0.004)

    # --- ornamento de capô ORIGINAL: base, corpo, asas e um "A" ---
    oy, oz = yc - 0.02, gz1 + 0.02
    cilindro("Ornamento_Base", 0.028, 0.025, (0, oy, oz + 0.012), "Z", col, M["cromo"])
    cilindro("Ornamento_Corpo", 0.012, 0.12, (0, oy + 0.01, oz + 0.085), "Z", col, M["cromo"], raio2=0.006)
    for s in (1, -1):
        asa = caixa(f"Ornamento_Asa_{s:+d}", (0.09, 0.012, 0.035), (s * 0.04, oy - 0.015, oz + 0.12), col, M["cromo"], 0.004)
        asa.rotation_euler = (math.radians(-25), math.radians(s * -20), math.radians(s * 25))
    letra = texto("Ornamento_A", "A", 0.06, (0, oy + 0.03, oz + 0.165), (math.radians(80), 0, math.pi), col, M["cromo"], 0.006)

    # --- faróis: caixa preta quadrada com 2 faróis redondos + anel de LED, de cada lado ---
    fz = 0.80
    for s, lado in ((1, "Dir"), (-1, "Esq")):
        xc = s * 0.74
        caixa(f"Farol_Caixa_{lado}", (0.58, 0.04, 0.32), (xc, yf_pod + 0.01, fz), col, M["fosco"], 0.025)
        for k, dx in enumerate((-0.135, 0.135)):
            x = xc + dx
            cilindro(f"Farol_Refletor_{lado}_{k}", 0.095, 0.03, (x, yf_pod + 0.035, fz), "Y", col, M["refletor"])
            cilindro(f"Farol_Lente_{lado}_{k}", 0.05, 0.02, (x, yf_pod + 0.05, fz), "Y", col, M["vidro"])
            toro(f"Farol_LED_{lado}_{k}", 0.082, 0.008, (x, yf_pod + 0.053, fz), "Y", col, M["led"], 40, 8)
        caixa(f"Seta_{lado}", (0.12, 0.03, 0.05), (s * 0.98, yf_pod + 0.01, fz - 0.19), col, M["seta"], 0.008)

    # --- para-choque: barra cromada larga com 7 entradas de tela ---
    bz0, bz1 = 0.10, 0.60
    by = yf + 0.12
    larg = W * 2 + 0.06
    caixa("ParaChoque_Topo", (larg, 0.16, 0.07), (0, by, bz1 - 0.035), col, M["cromo"], 0.02)
    caixa("ParaChoque_Base", (larg, 0.16, 0.06), (0, by, bz0 + 0.03), col, M["cromo"], 0.02)
    n = 7
    xs = [-larg / 2 + larg * i / n for i in range(n + 1)]
    for i, x in enumerate(xs):
        caixa(f"ParaChoque_Divisor_{i}", (0.05, 0.15, bz1 - bz0 - 0.10), (max(min(x, larg / 2 - 0.025), -larg / 2 + 0.025), by, (bz0 + bz1) / 2), col, M["cromo"], 0.01)
    for i in range(n):
        xm = (xs[i] + xs[i + 1]) / 2
        caixa(f"ParaChoque_Tela_{i}", (larg / n - 0.06, 0.01, bz1 - bz0 - 0.13), (xm, by - 0.03, (bz0 + bz1) / 2), col, M["tela"])
    caixa("ParaChoque_Lamina", (larg - 0.10, 0.20, 0.025), (0, by + 0.03, bz0 - 0.015), col, M["fosco"], 0.006)
    # cantos que dobram para a lateral
    for s in (1, -1):
        caixa(f"ParaChoque_Canto_{s:+d}", (0.06, 0.42, bz1 - bz0), (s * (larg / 2 - 0.02), by - 0.24, (bz0 + bz1) / 2),
              col, M["cromo"], 0.022)
    # suporte escuro entre o para-choque e a carroceria (não fica vão aparecendo)
    caixa("ParaChoque_Suporte", (larg - 0.2, 0.12, bz1 - bz0 - 0.05), (0, yf + 0.02, (bz0 + bz1) / 2), col, M["fosco"])
    return relatorio(col)


# ============================================================
# 6. ETAPA 3 — RODAS (raios de arame, faixa branca, prontas para girar)
# ============================================================
def _cilindro_bm(bm, p0, p1, r, lados=6):
    """Acrescenta um cilindrinho entre p0 e p1 num bmesh (para os raios)."""
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    eixo = d.normalized()
    tmp = Vector((1, 0, 0)) if abs(eixo.x) < 0.9 else Vector((0, 1, 0))
    u = eixo.cross(tmp).normalized()
    v = eixo.cross(u)
    a, b = [], []
    for i in range(lados):
        t = 2 * math.pi * i / lados
        off = (u * math.cos(t) + v * math.sin(t)) * r
        a.append(bm.verts.new(p0 + off))
        b.append(bm.verts.new(p1 + off))
    for i in range(lados):
        j = (i + 1) % lados
        bm.faces.new((a[i], a[j], b[j], b[i]))


def rodas():
    M = materiais()
    col = colecao(COLECOES[3], limpar=True)
    W = P["largura"] / 2
    ee = P["entre_eixos"] / 2
    R = P["raio_roda"]
    lp = P["largura_pneu"]
    xr = W - lp / 2 + 0.02                          # rodas um pouco para dentro (stance)
    nomes = []
    for nome, sx, sy in (("DE", -1, 1), ("DD", 1, 1), ("TE", -1, -1), ("TD", 1, -1)):
        pai = bpy.data.objects.new(f"Roda_{nome}", None)
        pai.empty_display_type = "SPHERE"
        pai.empty_display_size = 0.1
        pai.location = (sx * xr, sy * ee, R)
        pai.rotation_euler = (0, 0, 0 if sx > 0 else math.pi)   # lado de fora sempre em +X local
        col.objects.link(pai)
        # pneu (toro achatado) — a faixa branca vem do material
        pneu = toro(f"Pneu_{nome}", R - 0.075, 0.075, (0, 0, 0), "X", col, [M["pneu"], M["faixa"]], 64, 20,
                    escala_axial=lp / 0.15, pai=pai)
        for f in pneu.data.polygons:          # faixa branca: lado de fora, entre os raios 0,252 e 0,322 m
            c = f.center
            r = math.hypot(c.y, c.z)
            f.material_index = 1 if (c.x > 0.015 and 0.252 < r < 0.322) else 0
        # aro, barril e cubo
        toro(f"Aro_{nome}", 0.228, 0.016, (0.035, 0, 0), "X", col, M["cromo"], 64, 12, pai=pai)
        cilindro(f"Barril_{nome}", 0.226, 0.10, (-0.085, 0, 0), "X", col, M["fosco"], 48, pai=pai)   # fica ATRÁS dos raios
        cilindro(f"Cubo_{nome}", 0.065, 0.12, (0.04, 0, 0), "X", col, M["cromo"], 32, pai=pai)
        cilindro(f"Calota_{nome}", 0.05, 0.03, (0.105, 0, 0), "X", col, M["cromo"], 32, pai=pai, raio2=0.035)
        # 48 raios cruzados (arame): metade sai do flange de fora, metade do de dentro
        me = bpy.data.meshes.new(f"Raios_{nome}")
        bm = bmesh.new()
        n = 48
        for i in range(n):
            a = 2 * math.pi * i / n
            torcao = (math.pi / 7) * (1 if i % 2 == 0 else -1)
            xf = 0.075 if (i // 2) % 2 == 0 else 0.005
            p0 = (xf, 0.055 * math.cos(a), 0.055 * math.sin(a))
            p1 = (0.03, 0.218 * math.cos(a + torcao), 0.218 * math.sin(a + torcao))
            _cilindro_bm(bm, p0, p1, 0.0035)
        bm.to_mesh(me)
        bm.free()
        _obj(f"Raios_{nome}", me, col, M["cromo"], (0, 0, 0), pai)
        nomes.append(pai.name)
    return relatorio(col)


# ============================================================
# 7. ETAPA 4 — TURBOS (4 tubos em fileira + entrada de ar, cada lado)
# ============================================================
def turbos():
    M = materiais()
    col = colecao(COLECOES[4], limpar=True)
    W = P["largura"] / 2
    ee = P["entre_eixos"] / 2
    y0 = ee - P["raio_arco"] - 0.24            # logo atrás do para-lama dianteiro
    for s, lado in ((1, "Dir"), (-1, "Esq")):
        for i in range(4):
            y = y0 - i * 0.135
            x = s * (W + 0.05)
            cilindro(f"Turbo_Flange_{lado}_{i}", 0.068, 0.02, (s * (W + 0.01), y, 0.74), "X", col, M["cromo"], 32)
            cilindro(f"Turbo_Tubo_{lado}_{i}", 0.055, 0.17, (s * (W + 0.085), y, 0.74), "X", col, M["cromo"], 32)
            toro(f"Turbo_Borda_{lado}_{i}", 0.055, 0.009, (s * (W + 0.17), y, 0.74), "X", col, M["cromo"], 32, 8)
            cilindro(f"Turbo_Brilho_{lado}_{i}", 0.047, 0.004, (s * (W + 0.171), y, 0.74), "X", col, M["turbo_azul"], 32)
        # entrada de ar com tela embaixo dos tubos
        ym = y0 - 1.5 * 0.13
        caixa(f"Entrada_Moldura_{lado}", (0.02, 0.58, 0.20), (s * (W + 0.008), ym, 0.52), col, M["cromo"], 0.008)
        caixa(f"Entrada_Tela_{lado}", (0.012, 0.52, 0.15), (s * (W + 0.016), ym, 0.52), col, M["tela"])
    return relatorio(col)


# ============================================================
# 8. ETAPA 6 — RUA À NOITE (paralelepípedo, calçada, casas, postes)
# ============================================================
def _mat_paralelepipedo():
    m, b, nt = _principled("AMG_Paralelepipedo")
    _por(b, "Roughness", 0.8)
    coord = nt.nodes.new("ShaderNodeTexCoord")
    tij = nt.nodes.new("ShaderNodeTexBrick")
    tij.inputs["Scale"].default_value = 5.0           # blocos ~20 cm (coordenadas em m)
    tij.inputs["Mortar Size"].default_value = 0.03
    tij.inputs["Color1"].default_value = (0.30, 0.29, 0.27, 1)
    tij.inputs["Color2"].default_value = (0.20, 0.20, 0.19, 1)
    tij.inputs["Mortar"].default_value = (0.05, 0.05, 0.05, 1)
    tij.offset = 0.5
    tij.squash = 1.0
    nt.links.new(coord.outputs["Object"], tij.inputs["Vector"])
    nt.links.new(tij.outputs["Color"], b.inputs["Base Color"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.6
    nt.links.new(tij.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    return m


def _mat_simples(nome, cor, rug=0.8):
    m, b, _ = _principled(nome)
    _por(b, "Base Color", cor); _por(b, "Roughness", rug)
    return m


def cenario():
    M = materiais()
    col = colecao(COLECOES[6], limpar=True)
    pedra = _mat_paralelepipedo()
    concreto = _mat_simples("AMG_Concreto", (0.35, 0.34, 0.32, 1))
    meio_fio = _mat_simples("AMG_MeioFio", (0.45, 0.44, 0.42, 1))
    grama = _mat_simples("AMG_Grama", (0.05, 0.10, 0.03, 1), 0.9)
    muro = _mat_simples("AMG_Muro", (0.55, 0.50, 0.42, 1))
    parede = _mat_simples("AMG_Parede_Casa", (0.45, 0.45, 0.44, 1))
    telhado = _mat_simples("AMG_Telhado", (0.10, 0.08, 0.07, 1))
    poste = _mat_simples("AMG_Poste", (0.35, 0.35, 0.36, 1), 0.6)
    arvore = _mat_simples("AMG_Folhas", (0.02, 0.06, 0.02, 1), 0.9)
    fio = _mat_simples("AMG_Fio", (0.01, 0.01, 0.01, 1), 0.5)

    # rua e calçada (a câmera fica na frente do carro, olhando para -Y; calçada à esquerda da foto = +X)
    caixa("Rua_Paralelepipedo", (12, 70, 0.02), (-3.0, -22, -0.01), col, pedra)
    caixa("MeioFio", (0.15, 70, 0.15), (2.05, -22, 0.075), col, meio_fio, 0.01)
    caixa("Calcada", (1.7, 70, 0.14), (2.95, -22, 0.07), col, concreto)
    caixa("Grama_Calcada", (0.45, 70, 0.15), (4.0, -22, 0.075), col, grama)
    caixa("Muro", (0.25, 70, 1.9), (4.35, -22, 0.95), col, muro, 0.01)

    # casas simples ao fundo (do outro lado da rua e no fim)
    def casa(nome, x, y, rot=0.0):
        c = caixa(f"{nome}_Parede", (6, 7, 3), (x, y, 1.5), col, parede, 0.02)
        me = bpy.data.meshes.new(f"{nome}_Telhado")
        bm = bmesh.new()
        pts = [(-3.4, 0), (3.4, 0), (0, 1.6)]
        a = [bm.verts.new((px, -3.8, pz)) for px, pz in pts]
        b = [bm.verts.new((px, 3.8, pz)) for px, pz in pts]
        bm.faces.new(a); bm.faces.new(list(reversed(b)))
        for i in range(3):
            j = (i + 1) % 3
            bm.faces.new((a[i], a[j], b[j], b[i]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me); bm.free()
        t = _obj(f"{nome}_Telhado", me, col, telhado, (x, y, 3.0))
        for k in range(2):   # janelas acesas
            caixa(f"{nome}_Janela_{k}", (0.9, 0.05, 0.9), (x - 1.2 + 2.4 * k, y + 3.52, 1.6), col, M["janela_casa"])
        c.rotation_euler.z = rot
        t.rotation_euler.z = rot
        return c

    casa("Casa_1", -9.5, -9.0)
    casa("Casa_2", -9.5, -21.0)
    casa("Casa_3", -2.0, -45.0)
    casa("Casa_4", 9.0, -36.0)

    # árvores / cercas vivas
    for i, (x, y, r) in enumerate(((-6.2, -3.0, 1.3), (-6.5, -15.0, 1.6), (5.6, -18.0, 1.4), (-6.0, -28.0, 1.5))):
        me = bpy.data.meshes.new(f"Arvore_{i}")
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=r)
        bm.to_mesh(me); bm.free()
        _obj(f"Arvore_{i}", me, col, arvore, (x, y, r * 0.9))

    # postes com luz: um amarelo perto do carro, um branco frio lá atrás
    postes = [((2.6, 3.2), (1.0, 0.62, 0.30), 3000, "Quente"), ((-5.2, -24.0), (0.75, 0.85, 1.0), 2000, "Fria")]
    topos = []
    for i, ((x, y), cor, pot, tipo) in enumerate(postes):
        cilindro(f"Poste_{i}", 0.09, 8.0, (x, y, 4.0), "Z", col, poste, 16)
        braco_x = -1.0 if x > 0 else 1.0
        caixa(f"Poste_Braco_{i}", (1.3, 0.06, 0.06), (x + braco_x * 0.6, y, 7.6), col, poste)
        lamp_pos = (x + braco_x * 1.2, y, 7.45)
        caixa(f"Poste_Luminaria_{i}", (0.45, 0.25, 0.10), lamp_pos, col, poste, 0.02)
        luz = bpy.data.lights.new(f"Luz_Poste_{tipo}", "SPOT")
        luz.energy = pot
        luz.color = cor
        luz.spot_size = math.radians(120)
        luz.spot_blend = 0.6
        luz.shadow_soft_size = 0.25
        lo = bpy.data.objects.new(f"Luz_Poste_{tipo}", luz)
        lo.location = (lamp_pos[0], lamp_pos[1], lamp_pos[2] - 0.12)
        col.objects.link(lo)
        brilho = bpy.data.materials.get(f"AMG_Lampada_{tipo}") or bpy.data.materials.new(f"AMG_Lampada_{tipo}")
        brilho.use_nodes = True
        nt = brilho.node_tree; nt.nodes.clear()
        em = nt.nodes.new("ShaderNodeEmission"); em.inputs[0].default_value = (*cor, 1); em.inputs[1].default_value = 30
        nt.links.new(em.outputs[0], nt.nodes.new("ShaderNodeOutputMaterial").inputs[0])
        caixa(f"Poste_Lampada_{i}", (0.30, 0.16, 0.02), (lamp_pos[0], lamp_pos[1], lamp_pos[2] - 0.06), col, brilho)
        topos.append((x, y, 7.9))

    # fios entre os postes (curvas com espessura, com barriga)
    def fio_entre(nome, a, b, barriga=0.6):
        cu = bpy.data.curves.new(nome, "CURVE")
        cu.dimensions = "3D"
        cu.bevel_depth = 0.008
        sp = cu.splines.new("POLY")
        n = 16
        sp.points.add(n - 1)
        for i in range(n):
            t = i / (n - 1)
            px = a[0] + (b[0] - a[0]) * t
            py = a[1] + (b[1] - a[1]) * t
            pz = a[2] + (b[2] - a[2]) * t - barriga * 4 * t * (1 - t)
            sp.points[i].co = (px, py, pz, 1)
        o = bpy.data.objects.new(nome, cu)
        o.data.materials.append(fio)
        col.objects.link(o)

    for k in range(3):
        fio_entre(f"Fio_{k}", (topos[0][0], topos[0][1], topos[0][2] - 0.15 * k),
                  (topos[1][0], topos[1][1], topos[1][2] - 0.15 * k), 0.8)
        fio_entre(f"Fio_Frente_{k}", (topos[0][0], topos[0][1], topos[0][2] - 0.15 * k),
                  (topos[0][0] - 0.5, 12.0, topos[0][2] - 0.4 - 0.15 * k), 0.5)
    return relatorio(col)


# ============================================================
# 9. ETAPA 7 — LUZ DA NOITE, CÂMERA (4:5 Instagram) E RENDER
# ============================================================
def luz_camera(motor="EEVEE"):
    col = colecao(COLECOES[7], limpar=True)
    cena = bpy.context.scene

    mundo = cena.world or bpy.data.worlds.new("Noite")
    cena.world = mundo
    mundo.use_nodes = True
    fundo = mundo.node_tree.nodes.get("Background")
    if fundo:
        fundo.inputs[0].default_value = (0.004, 0.006, 0.012, 1)
        fundo.inputs[1].default_value = 1.0

    # luz de preenchimento bem fraca (céu da noite) para o carro não sumir no preto
    lua = bpy.data.lights.new("Luz_Ceu_Noite", "SUN")
    lua.energy = 0.08
    lua.color = (0.6, 0.7, 1.0)
    lo = bpy.data.objects.new("Luz_Ceu_Noite", lua)
    lo.rotation_euler = (math.radians(55), 0, math.radians(-30))
    col.objects.link(lo)
    # rebatedor suave na lataria (dá os reflexos longos da foto)
    reb = bpy.data.lights.new("Luz_Reflexo", "AREA")
    reb.energy = 220
    reb.size = 3.0
    reb.color = (1.0, 0.75, 0.45)
    ro = bpy.data.objects.new("Luz_Reflexo", reb)
    ro.location = (1.5, 5.5, 4.2)
    ro.rotation_euler = (math.radians(-50), 0, math.radians(10))
    col.objects.link(ro)
    # faixa de luz fria e fraca do outro lado (contorno da lataria)
    cont = bpy.data.lights.new("Luz_Contorno", "AREA")
    cont.energy = 120
    cont.size = 6.0
    cont.color = (0.65, 0.78, 1.0)
    co = bpy.data.objects.new("Luz_Contorno", cont)
    co.location = (-4.0, 1.0, 3.0)
    co.rotation_euler = (0, math.radians(-60), 0)
    col.objects.link(co)

    alvo = bpy.data.objects.new("Camera_Alvo", None)
    alvo.location = (0.10, 0.9, 0.66)
    col.objects.link(alvo)
    cam_d = bpy.data.cameras.new("Camera_AMARGEDOM")
    cam_d.lens = 32
    cam = bpy.data.objects.new("Camera_AMARGEDOM", cam_d)
    cam.location = (2.35, 7.6, 1.45)
    col.objects.link(cam)
    t = cam.constraints.new("TRACK_TO")
    t.target = alvo
    t.track_axis = "TRACK_NEGATIVE_Z"
    t.up_axis = "UP_Y"
    cena.camera = cam

    r = cena.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = 1080, 1350, 100
    if motor.upper().startswith("CYCLES"):
        r.engine = "CYCLES"
        cena.cycles.samples = 128
        cena.cycles.use_denoising = True
    else:
        for nome in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
            try:
                r.engine = nome
                break
            except TypeError:
                continue
        ev = cena.eevee
        for atr, val in (("use_raytracing", True), ("taa_render_samples", 64), ("use_shadows", True)):
            if hasattr(ev, atr):
                try:
                    setattr(ev, atr, val)
                except Exception:  # noqa: BLE001
                    pass
    try:
        cena.view_settings.view_transform = "AgX"
        cena.view_settings.look = "AgX - Medium High Contrast"
    except Exception:  # noqa: BLE001
        pass
    return f"Câmera {cam.name} (35 mm aprox., 1080x1350) e luz da noite prontas. Motor: {r.engine}"


def renderizar(caminho, motor=None):
    """Renderiza a câmera e salva a imagem. Demora (minutos). Só chame se o usuário pediu."""
    cena = bpy.context.scene
    if motor:
        luz_camera(motor)
    cena.render.filepath = caminho
    bpy.ops.render.render(write_still=True)
    return f"Render salvo em {caminho}"


# ============================================================
# 10. CONFERÊNCIA, SALVAR E ORQUESTRADOR
# ============================================================
def _caixa_mundo(objs):
    mn = Vector((1e9, 1e9, 1e9)); mx = Vector((-1e9, -1e9, -1e9))
    achou = False
    for o in objs:
        if o.type not in {"MESH", "CURVE", "FONT"}:
            continue
        for c in o.bound_box:
            p = o.matrix_world @ Vector(c)
            mn = Vector(map(min, mn, p)); mx = Vector(map(max, mx, p))
            achou = True
    return (mn, mx) if achou else (None, None)


def relatorio(col=None):
    """Texto curto: objetos e tamanho total. Sem 'col', mede o carro inteiro."""
    bpy.context.view_layer.update()
    if col is None:
        objs = []
        for k in (1, 2, 3, 4):
            c = bpy.data.collections.get(COLECOES[k])
            if c:
                objs += list(c.objects)
        nome = "AMARGEDOM (carro inteiro)"
    else:
        objs = list(col.objects)
        nome = col.name
    mn, mx = _caixa_mundo(objs)
    if mn is None:
        return f"{nome}: vazio"
    d = mx - mn
    return (f"{nome}: {len(objs)} objetos · tamanho {d.x:.2f} x {d.y:.2f} x {d.z:.2f} m "
            f"(largura x comprimento x altura) · de z={mn.z:.3f} até z={mx.z:.3f}")


def salvar():
    if bpy.data.filepath:
        bpy.ops.wm.save_mainfile()
        return f"Salvo: {bpy.data.filepath}"
    return "ATENÇÃO: arquivo ainda sem nome — peça ao usuário para salvar o .blend (File > Save As)."


def apagar_padrao():
    """Tira o cubo, a câmera e a luz padrão do Blender (só se tiverem os nomes de fábrica)."""
    tirados = []
    for nome in ("Cube", "Camera", "Light"):
        o = bpy.data.objects.get(nome)
        if o is not None:
            bpy.data.objects.remove(o, do_unlink=True)
            tirados.append(nome)
    return f"Padrão removido: {', '.join(tirados) or 'nada'}"


def construir(etapas="1234567", motor="EEVEE", salvar_arquivo=True):
    """
    Constrói tudo, etapa por etapa (1 carroceria, 2 frente, 3 rodas, 4 turbos,
    5 materiais, 6 rua, 7 luz/câmera). Devolve o relatório. Salva ao fim de cada etapa.
    """
    linhas = [f"amargedom.py v{VERSAO}", apagar_padrao()]
    acoes = {"1": carroceria, "2": frente, "3": rodas, "4": turbos,
             "5": lambda: f"Materiais: {len(materiais())} prontos", "6": cenario,
             "7": lambda: luz_camera(motor)}
    for e in str(etapas):
        if e in acoes:
            linhas.append(f"ETAPA {e}: " + acoes[e]())
            if salvar_arquivo and bpy.data.filepath:
                bpy.ops.wm.save_mainfile()
    linhas.append(relatorio())
    if salvar_arquivo:
        linhas.append(salvar())
    return "\n".join(linhas)


def abrir_portas(angulo=70, quais=("Frente", "Suicida"), lados=("Dir", "Esq"), animar=False, quadro=1, duracao=36):
    """
    Abre as portas (graus). A da frente gira pela dobradiça da frente; a SUICIDA pela de trás,
    abrindo ao contrário. angulo=0 fecha. animar=True grava chaves: fechada no 'quadro' e aberta
    em 'quadro + duracao'.
    """
    feitos = []
    for lado in lados:
        s = 1 if lado == "Dir" else -1
        for tipo in quais:
            pv = bpy.data.objects.get(f"Dobradica_{tipo}_{lado}")
            if pv is None:
                continue
            sinal = 1 if tipo == "Frente" else -1      # suicida abre para o outro lado
            alvo = math.radians(angulo) * sinal * s
            if animar:
                pv.rotation_euler.z = 0.0
                pv.keyframe_insert("rotation_euler", index=2, frame=quadro)
                pv.rotation_euler.z = alvo
                pv.keyframe_insert("rotation_euler", index=2, frame=quadro + duracao)
            else:
                pv.rotation_euler.z = alvo
            feitos.append(f"{tipo}_{lado}")
    return f"Portas {', '.join(feitos) or 'nenhuma'} → {angulo}°" + (" (animado)" if animar else "")


def triangulos():
    """Quantos triângulos o carro tem (com modificadores) — por coleção e total."""
    dg = bpy.context.evaluated_depsgraph_get()
    linhas, total = [], 0
    for k in (1, 2, 3, 4):
        c = bpy.data.collections.get(COLECOES[k])
        if not c:
            continue
        t = 0
        for o in c.objects:
            if o.type in {"MESH", "CURVE", "FONT"}:
                ev = o.evaluated_get(dg)
                me = ev.to_mesh()
                t += sum(len(p.vertices) - 2 for p in me.polygons)
                ev.to_mesh_clear()
        linhas.append(f"{c.name}: {t:,} tri".replace(",", "."))
        total += t
    linhas.append(f"TOTAL: {total:,} triângulos".replace(",", "."))
    return "\n".join(linhas)


def exportar_jogo(caminho, portas_fechadas=True):
    """
    Exporta SÓ o carro (coleções 1 a 4) para .glb, pronto para Godot/Unity:
      • modificadores aplicados (bevel) · materiais PBR (pintura com verniz, cromo, vidro, emissão)
      • frente do carro → -Z do glTF (no Godot, -Z é a "frente" padrão) · Y para cima · metros
      • nós separados: Roda_DE/DD/TE/TD (pivô no eixo, giram no X local) e Dobradica_* (portas)
    A rua, as luzes e a câmera NÃO vão.
    """
    if portas_fechadas:
        abrir_portas(0)
    cena = bpy.context.scene
    for o in cena.objects:
        o.select_set(False)
    n = 0
    for k in (1, 2, 3, 4):
        c = bpy.data.collections.get(COLECOES[k])
        if not c:
            continue
        for o in c.objects:
            o.hide_set(False)
            o.select_set(True)
            n += 1
    if n == 0:
        return "Nada para exportar: construa o carro antes (etapas 1 a 4)."
    if not caminho.lower().endswith(".glb"):
        caminho += ".glb"
    bpy.ops.export_scene.gltf(filepath=caminho, export_format="GLB", use_selection=True,
                              export_apply=True, export_yup=True)
    import os
    tam = os.path.getsize(caminho) / 1e6 if os.path.exists(caminho) else 0
    return f"Exportado: {caminho} ({tam:.1f} MB, {n} objetos)\n" + triangulos()


# ============================================================
# 11. EXPORTAR PARA JOGO (Unity) — FBX com rodas e portas separadas
# ============================================================
def _faixa_branca_por_face(me, mat_faixa):
    """O pneu tem a faixa branca feita no shader (não vai para a Unity). Aqui ela vira um material de verdade."""
    me.materials.append(mat_faixa)
    idx = len(me.materials) - 1
    for f in me.polygons:
        c = f.center
        r = math.hypot(c.y, c.z)
        if 0.252 < r < 0.322 and c.x > 0.015:
            f.material_index = idx


def exportar_unity(caminho, girar_frente=True, manter_no_blender=False):
    """
    Exporta o carro (sem a rua) em FBX pronto para a Unity:
      AMARGEDOM (raiz)
        ├─ AMG_Corpo                  carroceria + frente + turbos (modificadores aplicados)
        ├─ AMG_Porta_Frente_Dir/Esq   origem na dobradiça (gire em Y na Unity para abrir)
        ├─ AMG_Porta_Suicida_Dir/Esq  origem na dobradiça de trás
        └─ AMG_Roda_DE/DD/TE/TD       origem no centro do eixo (para WheelCollider / girar)
    Escala 1 unidade = 1 metro. girar_frente=True deixa a frente do carro no +Z da Unity.
    Devolve os triângulos de cada peça.
    """
    from mathutils import Matrix
    if bpy.context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    dg = bpy.context.evaluated_depsgraph_get()
    R = Matrix.Rotation(math.pi, 4, "Z") if girar_frente else Matrix.Identity(4)
    exp = colecao("_Exportar_Unity", limpar=True)
    faixa = bpy.data.materials.get("AMG_Faixa_Branca") or bpy.data.materials.new("AMG_Faixa_Branca")
    faixa.diffuse_color = (0.82, 0.82, 0.80, 1)
    if faixa.use_nodes and faixa.node_tree.nodes.get("Principled BSDF"):
        faixa.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.82, 0.82, 0.80, 1)

    def grupo(nome, objs, origem_mundo):
        """Junta 'objs' numa malha só, com a origem em 'origem_mundo'."""
        pr = R @ Vector(origem_mundo)
        malhas = []
        for o in objs:
            if o.type not in {"MESH", "FONT", "CURVE"}:
                continue
            me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
            if o.name.startswith("Pneu_"):
                _faixa_branca_por_face(me, faixa)
            me.transform(Matrix.Translation(-pr) @ R @ o.matrix_world)
            malhas.append(me)
        if not malhas:
            return None
        # junta tudo num bmesh, mapeando os materiais pelo nome
        mats, final = [], bpy.data.meshes.new(nome)
        bm = bmesh.new()
        for me in malhas:
            mapa = []
            for m in me.materials:
                if m not in mats:
                    mats.append(m)
                mapa.append(mats.index(m))
            n_antes = len(bm.faces)
            bm.from_mesh(me)
            bm.faces.ensure_lookup_table()
            for f in bm.faces[n_antes:]:
                if mapa:
                    f.material_index = mapa[min(f.material_index, len(mapa) - 1)]
            bpy.data.meshes.remove(me)
        bm.to_mesh(final)
        bm.free()
        for m in mats:
            final.materials.append(m)
        ob = bpy.data.objects.new(nome, final)
        ob.location = pr
        exp.objects.link(ob)
        return ob

    raiz = bpy.data.objects.new("AMARGEDOM", None)
    exp.objects.link(raiz)
    pecas = []
    c1 = bpy.data.collections.get(COLECOES[1])
    corpo_objs = [o for o in c1.objects if not (o.parent and o.parent.name.startswith("Dobradica_"))] if c1 else []
    for k in (2, 4):
        c = bpy.data.collections.get(COLECOES[k])
        if c:
            corpo_objs += list(c.objects)
    pecas.append(grupo("AMG_Corpo", corpo_objs, (0, 0, 0)))
    for pv in [o for o in bpy.data.objects if o.name.startswith("Dobradica_")]:
        rot_antes = pv.rotation_euler.z
        pv.rotation_euler.z = 0.0                     # exporta com a porta FECHADA
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        nome = pv.name.replace("Dobradica_", "AMG_Porta_")
        pecas.append(grupo(nome, list(pv.children), pv.matrix_world.translation))
        pv.rotation_euler.z = rot_antes
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    for nome in ("Roda_DE", "Roda_DD", "Roda_TE", "Roda_TD"):
        e = bpy.data.objects.get(nome)
        if e:
            pecas.append(grupo("AMG_" + nome, list(e.children), e.matrix_world.translation))
    pecas = [p for p in pecas if p is not None]
    for p in pecas:
        p.parent = raiz

    # seleciona só o que vai para o FBX
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    for o in [raiz] + pecas:
        o.select_set(True)
    bpy.context.view_layer.objects.active = raiz
    bpy.ops.export_scene.fbx(
        filepath=caminho, use_selection=True, object_types={"EMPTY", "MESH"},
        apply_unit_scale=True, apply_scale_options="FBX_SCALE_UNITS", bake_space_transform=True,
        axis_forward="-Z", axis_up="Y", use_mesh_modifiers=True, mesh_smooth_type="FACE",
        add_leaf_bones=False, path_mode="AUTO")

    linhas = [f"FBX salvo: {caminho}"]
    total = 0
    for p in pecas:
        tri = sum(len(f.vertices) - 2 for f in p.data.polygons)
        total += tri
        linhas.append(f"  {p.name}: {tri:,} triângulos · {len(p.data.materials)} materiais".replace(",", "."))
    linhas.append(f"  TOTAL: {total:,} triângulos".replace(",", "."))
    if not manter_no_blender:
        colecao("_Exportar_Unity", limpar=True)
        bpy.data.objects.remove(bpy.data.objects["AMARGEDOM"], do_unlink=True) if bpy.data.objects.get("AMARGEDOM") else None
        c = bpy.data.collections.get("_Exportar_Unity")
        if c:
            bpy.data.collections.remove(c)
    return "\n".join(linhas)


def girar_rodas(voltas_por_segundo=2.0, quadros=120, fps=30):
    """Anima as 4 rodas girando (para vídeo/motion blur)."""
    for nome in ("Roda_DE", "Roda_DD", "Roda_TE", "Roda_TD"):
        o = bpy.data.objects.get(nome)
        if o is None:
            continue
        o.rotation_mode = "XYZ"
        base = o.rotation_euler.copy()
        o.rotation_euler = base
        o.keyframe_insert("rotation_euler", index=0, frame=1)
        o.rotation_euler.x = base.x - 2 * math.pi * voltas_por_segundo * quadros / fps
        o.keyframe_insert("rotation_euler", index=0, frame=1 + quadros)
    return "Rodas animadas."
