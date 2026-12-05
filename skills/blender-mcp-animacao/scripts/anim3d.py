"""
anim3d.py — biblioteca de ANIMAÇÃO para usar no Blender pelo MCP (execute_blender_code).

COMO CARREGAR (uma vez por sessão do Blender):
    import sys, importlib.util, os
    p = os.path.expanduser("~/.claude/skills/blender-mcp-animacao/scripts/anim3d.py")
    spec = importlib.util.spec_from_file_location("anim3d", p)
    mod = importlib.util.module_from_spec(spec); sys.modules["anim3d"] = mod; spec.loader.exec_module(mod)
    print(mod.ajuda())

DEPOIS, em cada chamada:
    import anim3d as a

REGRAS DA BIBLIOTECA
  • POSIÇÕES em MILÍMETROS, ÂNGULOS em GRAUS, tempo em QUADROS (frames).
  • Funciona no Blender 5.x (ações em camadas/slots: NÃO existe mais action.fcurves).
  • A animação é gravada em quadros-chave (keyframes): vai junto ao exportar FBX/glTF (Unity, Godot, web).
"""

# ============================================================
# 1. IMPORTS E AJUDANTES
# ============================================================
import math

import bpy
from mathutils import Matrix, Vector

VERSAO = "1.0.1"


def mm(v):
    return v / 1000.0


def _vec_mm(xyz):
    return Vector((mm(xyz[0]), mm(xyz[1]), mm(xyz[2])))


def obj(nome):
    o = bpy.data.objects.get(nome)
    if o is None:
        raise KeyError(f"Objeto '{nome}' não existe. Alguns objetos: {[x.name for x in bpy.data.objects][:40]}")
    return o


def _lista(alvos):
    if isinstance(alvos, (list, tuple)):
        return [obj(a) if isinstance(a, str) else a for a in alvos]
    if isinstance(alvos, str) and alvos in bpy.data.collections:
        return list(bpy.data.collections[alvos].all_objects)
    return [obj(alvos) if isinstance(alvos, str) else alvos]


# ============================================================
# 2. CENA: FPS, INTERVALO E QUADRO ATUAL
# ============================================================
def configurar(fps=24, inicio=1, fim=96):
    """Define quadros por segundo e o intervalo da animação."""
    cena = bpy.context.scene
    cena.render.fps = fps
    cena.render.fps_base = 1.0
    cena.frame_start, cena.frame_end = inicio, fim
    return {"fps": fps, "inicio": inicio, "fim": fim, "segundos": round((fim - inicio + 1) / fps, 2)}


def quadro(n):
    """Vai para o quadro n (atualiza toda a cena)."""
    bpy.context.scene.frame_set(int(n))


# ============================================================
# 3. QUADROS-CHAVE E CURVAS
# ============================================================
def chave(alvo, quadro_n, local=None, rot=None, escala=None):
    """
    Grava um quadro-chave. Só grava o que for informado:
      local=(x, y, z) mm   rot=(x, y, z) graus   escala=(x, y, z)
    """
    o = obj(alvo) if isinstance(alvo, str) else alvo
    if local is not None:
        o.location = _vec_mm(local)
        o.keyframe_insert("location", frame=quadro_n)
    if rot is not None:
        o.rotation_mode = "XYZ"
        o.rotation_euler = tuple(math.radians(v) for v in rot)
        o.keyframe_insert("rotation_euler", frame=quadro_n)
    if escala is not None:
        o.scale = escala
        o.keyframe_insert("scale", frame=quadro_n)


def curvas(alvo):
    """Todas as F-curves de um objeto, no jeito do Blender 5.x (camadas → faixa → channelbag do slot).
    (No 4.3 ou antes cai no action.fcurves antigo.)"""
    o = obj(alvo) if isinstance(alvo, str) else alvo
    ad = o.animation_data
    if ad is None or ad.action is None:
        return []
    act = ad.action
    if hasattr(act, "layers"):
        saida = []
        slot = getattr(ad, "action_slot", None)
        for camada in act.layers:
            for faixa in camada.strips:
                cb = faixa.channelbag(slot) if slot is not None else None
                if cb is not None:
                    saida.extend(cb.fcurves)
        return saida
    return list(act.fcurves)


def interpolacao(alvos, tipo="LINEAR"):
    """Muda o jeito de ir de uma chave à outra: "LINEAR" (velocidade constante),
    "BEZIER" (suave, acelera e freia), "CONSTANT" (pula, sem transição)."""
    for o in _lista(alvos):
        for fc in curvas(o):
            for k in fc.keyframe_points:
                k.interpolation = tipo


def repetir(alvos):
    """Faz a animação se repetir para sempre (modificador Cycles em cada curva)."""
    for o in _lista(alvos):
        for fc in curvas(o):
            if not any(m.type == "CYCLES" for m in fc.modifiers):
                fc.modifiers.new("CYCLES")


def limpar_animacao(alvos):
    """Apaga TODA a animação dos objetos (posição volta a ser fixa)."""
    for o in _lista(alvos):
        o.animation_data_clear()


def quantas_chaves(alvo):
    return sum(len(fc.keyframe_points) for fc in curvas(alvo))


# ============================================================
# 4. MOVIMENTOS PRONTOS
# ============================================================
_IDX = {"X": 0, "Y": 1, "Z": 2}


def girar_continuo(alvo, eixo="Z", voltas=1, inicio=1, periodo=48, sentido=1, repetir_sempre=True):
    """
    Giro com velocidade constante: 'voltas' voltas em 'periodo' quadros, a partir do ângulo atual.
    Com repetir_sempre=True, continua girando depois (sem tranco no ponto de emenda).
    Dica: deixe o fim da cena em inicio + periodo - 1 para o loop ficar perfeito.
    """
    o = obj(alvo) if isinstance(alvo, str) else alvo
    o.rotation_mode = "XYZ"
    i = _IDX[eixo.upper()]
    base = list(math.degrees(v) for v in o.rotation_euler)
    fim_ang = list(base)
    fim_ang[i] += 360.0 * voltas * sentido
    chave(o, inicio, rot=base)
    chave(o, inicio + periodo, rot=fim_ang)
    o.rotation_euler = tuple(math.radians(v) for v in base)
    interpolacao(o, "LINEAR")
    if repetir_sempre:
        repetir(o)
    return o


def engrenar(motora, movida, dentes_motora, dentes_movida, eixo="Z", voltas_motora=None, inicio=1, periodo=96):
    """
    Duas engrenagens girando juntas: a movida gira ao contrário, na proporção dos dentes.
    Se voltas_motora não for dado, escolhe o menor número que fecha um loop perfeito para as duas.
    """
    if voltas_motora is None:
        voltas_motora = dentes_movida // math.gcd(dentes_motora, dentes_movida)
    voltas_movida = voltas_motora * dentes_motora / dentes_movida
    girar_continuo(motora, eixo, voltas_motora, inicio, periodo, sentido=1)
    girar_continuo(movida, eixo, voltas_movida, inicio, periodo, sentido=-1)
    return {"voltas_motora": voltas_motora, "voltas_movida": voltas_movida, "periodo": periodo}


def quicar(alvo, altura=300, quiques=4, quadros_por_quique=20, inicio=1, perda=0.6, chao=None):
    """
    Bola quicando: sobe e desce 'quiques' vezes, cada pulo 'perda' × mais baixo.
    No chão a curva é "quebrada" (bate e volta), no alto é suave (desacelera).
    altura e chao em mm; chao = z da base (padrão: z atual do objeto).
    """
    o = obj(alvo) if isinstance(alvo, str) else alvo
    x, y, z0 = (v * 1000 for v in o.location)
    base = z0 if chao is None else chao
    q, h, dur = inicio, altura, quadros_por_quique
    chave(o, q, local=(x, y, base + h))             # começa no alto
    for _ in range(quiques):
        q += dur // 2
        chave(o, q, local=(x, y, base))             # chão
        h *= perda
        dur = max(6, int(dur * 0.85))
        q += dur // 2
        chave(o, q, local=(x, y, base + h))         # alto
    for fc in curvas(o):
        if fc.data_path != "location" or fc.array_index != 2:
            continue
        for k in fc.keyframe_points:
            no_chao = abs(k.co[1] - mm(base)) < 1e-6
            k.interpolation = "BEZIER"
            k.handle_left_type = k.handle_right_type = "VECTOR" if no_chao else "AUTO_CLAMPED"
        fc.update()
    return q


def orbita_camera(centro=(0, 0, 0), raio=600, altura=300, inicio=1, periodo=120, lente=50, voltas=1):
    """
    Câmera dando volta em torno de 'centro' (mm), sempre olhando para ele.
    Cria um vazio "Orbita_Pivo" no centro; a câmera da cena vira filha dele e o pivô gira em Z.
    """
    cena = bpy.context.scene
    piv = bpy.data.objects.get("Orbita_Pivo")
    if piv is None:
        piv = bpy.data.objects.new("Orbita_Pivo", None)
        cena.collection.objects.link(piv)
    piv.location = _vec_mm(centro)
    piv.rotation_euler = (0, 0, 0)
    piv.animation_data_clear()
    cam = cena.camera
    if cam is None:
        cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
        cena.collection.objects.link(cam)
        cena.camera = cam
    cam.animation_data_clear()
    cam.constraints.clear()
    cam.parent = piv
    cam.matrix_parent_inverse = Matrix.Identity(4)
    cam.location = _vec_mm((0, -raio, altura))
    olhar = (Vector((0, 0, 0)) - cam.location)
    cam.rotation_euler = olhar.to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lente
    cam.data.clip_start = 0.001
    girar_continuo(piv, "Z", voltas, inicio, periodo)
    return cam


# ============================================================
# 5. MOTOR: PISTÕES E BIELAS SEGUINDO O VIRABREQUIM
# ============================================================
# Mesma convenção da skill blender-mcp-modelagem: virabrequim no eixo Y; ângulos em volta de Y
# (0° = para cima, +90° = para +X); fileira inclinada por 'angulo_cilindro'.

def _direcao(ang):
    r = math.radians(ang)
    return Vector((math.sin(r), 0.0, math.cos(r)))


def _pino_e_biela(C, M, ang_cil, L):
    ax = _direcao(ang_cil)
    rel = M - C
    a_ = rel.dot(ax)
    lat = (rel - ax * a_).length
    s = a_ + math.sqrt(max(L * L - lat * lat, 0.0))
    pino = C + ax * s
    v = M - pino
    return pino, math.degrees(math.atan2(-v.x, -v.z))


def cilindros_por_nome(angulos_moentes, bancos=None, centro=(0, 0, 150)):
    """
    Monta a lista de cilindros a partir dos NOMES da receita de motor (A1_Pistao, A1_Anel_1, A1_Pino, A1_Biela…).
    bancos = {"A": -45, "B": 45} (padrão V8 de 90°). O y de cada cilindro é lido do próprio pistão.
    """
    bancos = bancos or {"A": -45, "B": 45}
    cil = []
    for k, ang_m in enumerate(angulos_moentes, start=1):
        for letra, ang_c in bancos.items():
            p = f"{letra}{k}"
            if f"{p}_Pistao" not in bpy.data.objects:
                continue
            pecas = [n for n in (f"{p}_Pistao", f"{p}_Anel_1", f"{p}_Anel_2", f"{p}_Anel_3", f"{p}_Pino")
                     if n in bpy.data.objects]
            y = bpy.data.objects[f"{p}_Pistao"].location.y * 1000
            cil.append({"nome": p, "pecas": pecas, "biela": f"{p}_Biela", "angulo_cilindro": ang_c,
                        "angulo_moente": ang_m, "y": round(y, 3)})
    if not cil:
        raise KeyError("Nenhum cilindro encontrado com nomes tipo 'A1_Pistao'. Confira os nomes no relatório.")
    return cil


def _origem_no_eixo(vira, centro):
    """Põe a origem do virabrequim no eixo de giro (sem mexer na peça)."""
    bpy.context.view_layer.update()
    alvo = _vec_mm(centro)
    if (vira.matrix_world.translation - alvo).length < 1e-6:
        return
    local = vira.matrix_world.inverted() @ alvo
    vira.data.transform(Matrix.Translation(-local))
    vira.location = alvo


def animar_motor(cilindros, virabrequim="Virabrequim", centro=(0, 0, 150), curso=86, entre_centros=145,
                 voltas=1, quadros_por_volta=48, inicio=1, sentido=1, repetir_sempre=True):
    """
    Grava a animação do motor: o virabrequim gira e, em CADA quadro, cada pistão e biela vão para a
    posição certa (mesma conta do montar_cilindro). Resultado: tudo encaixado em qualquer quadro.
      cilindros: lista de cilindros_por_nome(...)
      voltas × quadros_por_volta = duração. Com repetir_sempre, o motor gira sem parar.
    Devolve um resumo com o maior erro de encaixe calculado.
    """
    vira = obj(virabrequim)
    limpar_animacao([vira] + [n for c in cilindros for n in c["pecas"]] + [c["biela"] for c in cilindros])
    vira.rotation_mode = "XYZ"
    vira.rotation_euler = (0, 0, 0)          # zera o giro ANTES de mexer na origem
    bpy.context.view_layer.update()
    _origem_no_eixo(vira, centro)
    C0 = Vector(centro)
    r = curso / 2
    total = voltas * quadros_por_volta
    for f in range(total + 1):
        q = inicio + f
        giro = sentido * 360.0 * f / quadros_por_volta
        chave(vira, q, rot=(0, giro, 0))
        for c in cilindros:
            C = C0.copy()
            C.y = c["y"]
            M = C + _direcao(c["angulo_moente"] + giro) * r
            pino, ang_b = _pino_e_biela(C, M, c["angulo_cilindro"], entre_centros)
            for n in c["pecas"]:
                chave(n, q, local=tuple(pino), rot=(0, c["angulo_cilindro"], 0))
            chave(c["biela"], q, local=tuple(pino), rot=(0, ang_b, 0))
    todos = [vira] + [obj(n) for c in cilindros for n in c["pecas"]] + [obj(c["biela"]) for c in cilindros]
    interpolacao(todos, "LINEAR")
    if repetir_sempre:
        repetir(todos)
    cena = bpy.context.scene
    cena.frame_start, cena.frame_end = inicio, inicio + total - 1
    quadro(inicio)
    return {"cilindros": len(cilindros), "quadros": total, "chaves_por_objeto": total + 1,
            "fim_da_cena": cena.frame_end}


def conferir_motor(cilindros, virabrequim="Virabrequim", centro=(0, 0, 150), curso=86, entre_centros=145,
                   quadros=None):
    """
    Confere de verdade, quadro a quadro: o olhal grande de cada biela está no moente do virabrequim
    (posição tirada do virabrequim GIRADO)? Imprime o maior erro (mm). Tem que dar ~0.
    """
    cena = bpy.context.scene
    if quadros is None:
        passo = max(1, (cena.frame_end - cena.frame_start) // 6)
        quadros = list(range(cena.frame_start, cena.frame_end + 1, passo))
    vira = obj(virabrequim)
    r = curso / 2
    pior = 0.0
    atual = cena.frame_current
    for q in quadros:
        quadro(q)
        giro = vira.matrix_world.to_3x3().normalized()          # só a rotação: não depende de onde está a origem
        for c in cilindros:
            C = Vector(centro)
            C.y = c["y"]
            moente = C + (giro @ (_direcao(c["angulo_moente"]) * r))
            b = obj(c["biela"])
            olhal = (b.matrix_world @ Vector((0, 0, -mm(entre_centros)))) * 1000
            pior = max(pior, (olhal - moente).length)
    # anéis: têm que ficar nas canaletas (acima do pino), não no centro do pino
    aneis_errados = []
    for c in cilindros:
        pist = next((obj(n) for n in c["pecas"] if n.endswith("_Pistao")), None)
        if pist is None:
            continue
        inv = pist.matrix_world.inverted()
        for n in c["pecas"]:
            if "_Anel_" not in n:
                continue
            o = obj(n)
            centro_local = sum((Vector(v) for v in o.bound_box), Vector()) / 8
            rel = inv @ (o.matrix_world @ centro_local)
            if rel.z * 1000 < 5 or abs(rel.x) > 1e-4 or abs(rel.y) > 1e-4:
                aneis_errados.append(f"{n} (z={rel.z * 1000:.1f} mm)")
    quadro(atual)
    ok = pior < 0.1 and not aneis_errados
    print(f"[conferir_motor] {len(quadros)} quadros × {len(cilindros)} cilindros: maior erro biela/moente = {pior:.3f} mm"
          f" | anéis fora da canaleta: {len(aneis_errados)} → {'OK' if ok else 'ERRO'}")
    if aneis_errados:
        print("   anéis errados:", ", ".join(aneis_errados[:6]), "..." if len(aneis_errados) > 6 else "")
    return ok


def posicao_em(alvo, quadro_n):
    """Posição (mm) e rotação (graus) de um objeto num quadro — para conferir animação com números."""
    o = obj(alvo) if isinstance(alvo, str) else alvo
    atual = bpy.context.scene.frame_current
    quadro(quadro_n)
    loc = tuple(round(v * 1000, 2) for v in o.matrix_world.translation)
    rot = tuple(round(math.degrees(v), 2) for v in o.matrix_world.to_euler())
    quadro(atual)
    return {"quadro": quadro_n, "posicao_mm": loc, "rotacao_graus": rot}


# ============================================================
# 6. RENDER
# ============================================================
def motor_render(nome="EEVEE"):
    opcoes = {e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items}
    alvo = {"EEVEE": "BLENDER_EEVEE", "CYCLES": "CYCLES", "WORKBENCH": "BLENDER_WORKBENCH"}[nome.upper()]
    if alvo == "BLENDER_EEVEE" and alvo not in opcoes and "BLENDER_EEVEE_NEXT" in opcoes:
        alvo = "BLENDER_EEVEE_NEXT"
    bpy.context.scene.render.engine = alvo
    return alvo


def render_video(caminho, motor="EEVEE", largura=1280, altura=720, porcentagem=100, amostras=16,
                 inicio=None, fim=None):
    """
    Renderiza a animação num MP4 (H.264). SÓ quando o usuário pedir: pode levar minutos.
    caminho: arquivo .mp4 (de preferência na mesma pasta do .blend).
    """
    cena = bpy.context.scene
    motor_render(motor)
    if cena.render.engine == "CYCLES":
        cena.cycles.samples = amostras
    elif hasattr(cena, "eevee") and hasattr(cena.eevee, "taa_render_samples"):
        cena.eevee.taa_render_samples = amostras
    cena.render.resolution_x, cena.render.resolution_y = largura, altura
    cena.render.resolution_percentage = porcentagem
    ims = cena.render.image_settings
    if "media_type" in ims.bl_rna.properties:
        ims.media_type = "VIDEO"
    else:
        ims.file_format = "FFMPEG"
    cena.render.ffmpeg.format = "MPEG4"
    cena.render.ffmpeg.codec = "H264"
    cena.render.ffmpeg.constant_rate_factor = "MEDIUM"
    cena.render.filepath = caminho
    i0, f0 = cena.frame_start, cena.frame_end
    if inicio is not None:
        cena.frame_start = inicio
    if fim is not None:
        cena.frame_end = fim
    try:
        bpy.ops.render.render(animation=True)
    finally:
        cena.frame_start, cena.frame_end = i0, f0
    return caminho


def render_quadro(caminho, quadro_n=None, motor="EEVEE", largura=1280, altura=720, amostras=16):
    """Renderiza UMA imagem (PNG) de um quadro — prévia leve da animação."""
    cena = bpy.context.scene
    motor_render(motor)
    if cena.render.engine == "CYCLES":
        cena.cycles.samples = amostras
    cena.render.resolution_x, cena.render.resolution_y = largura, altura
    ims = cena.render.image_settings
    if "media_type" in ims.bl_rna.properties:
        ims.media_type = "IMAGE"
    ims.file_format = "PNG"
    if quadro_n is not None:
        quadro(quadro_n)
    cena.render.filepath = caminho
    bpy.ops.render.render(write_still=True)
    return caminho


def exportar(caminho, alvos):
    """
    Exporta objetos COM a animação, como UM clipe só (o que Unity, Godot e Three.js esperam).
      .fbx → Unity (1 take "Scene"; escala e eixos de Unity: Y para cima)
      .glb → web/Godot (1 animação "Animation")
    alvos: nome de coleção, lista de objetos ou nomes. Mantém a seleção do usuário como estava.
    """
    objs = _lista(alvos)
    vl = bpy.context.view_layer
    antes_sel = [o for o in vl.objects if o.select_get()]
    antes_ativo = vl.objects.active
    escondidos = [o for o in objs if o.hide_get()]
    for o in vl.objects:
        o.select_set(False)
    for o in objs:
        o.hide_set(False)
        o.select_set(True)
    vl.objects.active = objs[0]
    try:
        if caminho.lower().endswith(".fbx"):
            bpy.ops.export_scene.fbx(filepath=caminho, use_selection=True, bake_anim=True,
                                     bake_anim_use_all_actions=False,   # o padrão (True) gera 1 take por combinação!
                                     bake_anim_use_nla_strips=False, add_leaf_bones=False,
                                     apply_scale_options="FBX_SCALE_ALL", axis_forward="-Z", axis_up="Y")
        elif caminho.lower().endswith((".glb", ".gltf")):
            bpy.ops.export_scene.gltf(filepath=caminho, use_selection=True, export_animations=True,
                                      export_animation_mode="ACTIVE_ACTIONS")   # 1 animação com tudo junto
        else:
            raise ValueError("Use .fbx (Unity) ou .glb (web/Godot).")
    finally:
        for o in vl.objects:
            o.select_set(False)
        for o in escondidos:
            o.hide_set(True)
        for o in antes_sel:
            o.select_set(True)
        vl.objects.active = antes_ativo
    import os
    return {"arquivo": caminho, "tamanho_kb": round(os.path.getsize(caminho) / 1024, 1), "objetos": len(objs)}


def salvar():
    if not bpy.data.filepath:
        raise RuntimeError("O arquivo nunca foi salvo.")
    bpy.ops.wm.save_mainfile(filepath=bpy.data.filepath)
    return bpy.data.filepath


# ============================================================
# 7. AJUDA
# ============================================================
def ajuda():
    return f"""anim3d {VERSAO} carregado. Posições em MM, ângulos em GRAUS, tempo em QUADROS.
CENA     configurar(fps, inicio, fim) · quadro(n)
CHAVES   chave(obj, quadro, local=, rot=, escala=) · curvas(obj) · interpolacao(objs, "LINEAR"|"BEZIER"|"CONSTANT")
         repetir(objs) · limpar_animacao(objs) · quantas_chaves(obj) · posicao_em(obj, quadro)
PRONTOS  girar_continuo(obj, eixo, voltas, inicio, periodo) · engrenar(motora, movida, dentes1, dentes2, eixo)
         quicar(obj, altura, quiques) · orbita_camera(centro, raio, altura, inicio, periodo)
MOTOR    cilindros_por_nome(angulos_moentes, bancos) · animar_motor(cilindros, ...) · conferir_motor(cilindros, ...)
RENDER   render_quadro(caminho, quadro) · render_video(caminho.mp4, ...) · motor_render("EEVEE") · salvar()
EXPORTAR exportar(caminho.fbx|.glb, colecao_ou_lista)   (1 clipe só — pronto para Unity/web)"""
