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

VERSAO = "1.5.1"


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
# 7. VÍDEO VITRINE DO V8: rotação variável, som, fumaça, câmera, Reels
# ============================================================
# Perfil de rotação de um "show" de 15 s (tempo em segundos, rpm). É esticado/encolhido
# para a duração pedida. A partida (0–1,1 s) é o motor de arranque girando devagar.
PERFIL_SHOW = [(0.0, 0.0), (0.15, 200.0), (1.0, 230.0), (1.15, 650.0), (1.5, 1900.0), (2.2, 1150.0), (3.0, 860.0),
               (6.0, 870.0), (6.35, 4300.0), (6.9, 1500.0), (7.6, 870.0), (9.4, 880.0), (10.3, 6300.0),
               (11.0, 6300.0), (11.8, 1600.0), (12.6, 870.0), (15.0, 860.0)]
IGNICAO_S = 1.1          # segundo em que o motor "pega" (no perfil de 15 s)


def _rpm_em(t, perfil, segundos):
    """rpm no instante t (s), com o perfil esticado para 'segundos'."""
    k = segundos / perfil[-1][0]
    pts = [(a * k, b) for a, b in perfil]
    if t <= pts[0][0]:
        return pts[0][1]
    for (t0, r0), (t1, r1) in zip(pts, pts[1:]):
        if t <= t1:
            u = (t - t0) / (t1 - t0)
            u = u * u * (3 - 2 * u)                     # suave (sem quina)
            return r0 + (r1 - r0) * u
    return pts[-1][1]


def voltas_visuais(rpm):
    """Velocidade que APARECE no vídeo (voltas por segundo). O motor real a 6000 rpm daria 100 voltas/s:
    a 30 quadros/s isso vira borrão ou parece girar ao contrário. Aqui a rotação é "câmera lenta"
    proporcional (raiz), com o som na rotação de verdade."""
    return 0.0 if rpm <= 0 else 1.2 * math.sqrt(rpm / 850.0)


def animar_motor_rpm(cilindros, segundos=15, fps=30, perfil=PERFIL_SHOW, virabrequim="Virabrequim",
                     centro=(0, 0, 150), curso=86, entre_centros=145, inicio=1, sentido=1):
    """
    Igual ao animar_motor, mas com a VELOCIDADE variando segundo o perfil de rpm (acelera, volta à marcha
    lenta...). Grava uma chave por quadro em todas as peças. Polias, ventoinha, engrenagens e turbos que
    seguem o virabrequim por driver acompanham sozinhos.
    """
    vira = obj(virabrequim)
    limpar_animacao([vira] + [n for c in cilindros for n in c["pecas"]] + [c["biela"] for c in cilindros])
    vira.rotation_mode = "XYZ"
    vira.rotation_euler = (0, 0, 0)
    bpy.context.view_layer.update()
    _origem_no_eixo(vira, centro)
    C0 = Vector(centro)
    r = curso / 2
    total = int(round(segundos * fps))
    giro = 0.0
    for f in range(total + 1):
        q = inicio + f
        if f:
            t = (f - 0.5) / fps
            giro += sentido * 360.0 * voltas_visuais(_rpm_em(t, perfil, segundos)) / fps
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
    quadro(inicio)
    return {"quadros": total, "voltas_no_video": round(giro / 360.0, 1)}


def som_motor_v8(caminho, segundos=15, perfil=PERFIL_SHOW, taxa=44100, semente=7):
    """
    SINTETIZA o som de um V8 virabrequim plano (o deste motor) seguindo o perfil de rpm e grava um WAV
    estéreo. Sem arquivo de fora: estouros de escape a cada explosão (4 por volta), ronco grave,
    zumbido do turbo que sobe com a rotação, e motor de arranque no começo.
    """
    import wave
    import numpy as np
    rng = np.random.default_rng(semente)
    n = int(segundos * taxa)
    t = np.arange(n) / taxa
    k = segundos / perfil[-1][0]
    tp = np.array([a * k for a, _ in perfil])
    rp = np.array([b for _, b in perfil])
    rpm = np.interp(t, tp, rp)
    nucleo = np.hanning(int(0.08 * taxa))
    rpm = np.convolve(rpm, nucleo / nucleo.sum(), mode="same")      # suaviza as rampas
    t_ign = IGNICAO_S * k
    ligado = t >= t_ign
    # --- explosões: 4 por volta (V8 = 8 cilindros a cada 2 voltas) -----------------------------
    f_exp = np.maximum(rpm, 1.0) / 60.0 * 4.0
    fase = np.cumsum(f_exp) / taxa
    idx = np.floor(fase).astype(np.int64)
    tau = (fase - idx) / f_exp                                        # s desde a última explosão
    # ordem das bancadas no escape como a de um V8 americano (E D E E D E D D): é o que dá o "ronco"
    amp_cil = np.array([1.0, 0.72, 0.96, 1.0, 0.70, 0.98, 0.74, 0.71])
    amp = amp_cil[idx % 8] * (0.9 + 0.2 * rng.random(idx.max() + 2)[idx])
    ruido = rng.standard_normal(n)
    ruido_g = np.convolve(ruido, np.ones(12) / 12, mode="same")        # ruído mais grave
    # cada explosão "toca" a ressonância do escape (3–4× a frequência das explosões) e some antes da próxima
    f_res = 3.3 * f_exp + 110.0
    decai = 2.2 * f_exp + 40.0
    estouro = np.exp(-tau * decai) * (np.sin(2 * np.pi * f_res * tau) * 0.75
                                      + 0.45 * np.sin(2 * np.pi * 1.6 * f_res * tau) + ruido_g * 0.35)
    escape = estouro * amp * ligado
    # harmônicos das explosões (as "linhas" que sobem no espectro quando acelera)
    harm = sum(c * np.sin(2 * np.pi * k * fase) for k, c in ((1, 0.35), (2, 0.5), (3, 0.42), (4, 0.3), (6, 0.15)))
    escape += 0.22 * harm * ligado
    # ronco grave contínuo
    ronco = 0.12 * np.sin(2 * np.pi * np.cumsum(f_exp / 2) / taxa) * ligado
    # ronco de admissão quando acelera (ar entrando: ruído grave filtrado, cresce com a carga)
    carga0 = np.clip((rpm - 1200) / 5000, 0, 1)
    admissao = 0.25 * carga0 * np.convolve(ruido, np.ones(30) / 30, mode="same") * 6.0
    # turbo: assobio que sobe com a rotação (só com o motor acelerado)
    carga = np.clip((rpm - 1500) / 4500, 0, 1)
    carga = np.convolve(carga, np.ones(int(0.25 * taxa)) / int(0.25 * taxa), mode="same")
    turbo = 0.08 * carga * (np.sin(2 * np.pi * np.cumsum(1800 + 5200 * carga) / taxa)
                            + 0.4 * np.sin(2 * np.pi * np.cumsum(2 * (1800 + 5200 * carga)) / taxa))
    # alívio do turbo quando tira o pé: "PSSSHH" (válvula de alívio) + "tu-tu-tu" (vibração do compressor)
    alivio = np.zeros(n)
    agudo = ruido - np.convolve(ruido, np.ones(6) / 6, mode="same")          # chiado agudo
    grave = np.convolve(ruido, np.ones(40) / 40, mode="same") * 4.0           # sopro grave
    for (ta, ra), (tb, rb) in zip(perfil, perfil[1:]):
        if ra > 3000 and rb < ra * 0.6:                                       # tirou o pé depois de acelerar
            i0 = int(ta * k * taxa)
            dur = int(0.9 * taxa)
            i1 = min(n, i0 + dur)
            tt = np.arange(i1 - i0) / taxa
            psss = np.clip(tt / 0.015, 0, 1) * np.exp(-tt / 0.32)
            freq_tu = 19 - 9 * np.clip(tt / 0.7, 0, 1)                        # o "tu-tu-tu" vai ficando lento
            tutu = (0.5 + 0.5 * np.sign(np.sin(2 * np.pi * np.cumsum(freq_tu) / taxa))) * np.exp(-tt / 0.45)
            tutu *= np.clip((tt - 0.06) / 0.05, 0, 1)
            alivio[i0:i1] += 0.55 * psss * agudo[i0:i1] + 0.35 * tutu * grave[i0:i1]
    # motor de arranque: zumbido + compressões sem explosão, antes da ignição
    arr = (~ligado) * (t > 0.05)
    arranque = arr * (0.08 * np.sin(2 * np.pi * np.cumsum(700 + 300 * np.clip(t / 0.4, 0, 1)) / taxa)
                      + 0.35 * np.exp(-tau * 30) * np.sin(2 * np.pi * 45 * tau))
    sinal = escape + ronco + turbo + arranque + admissao
    # passa-baixa leve (tira o chiado) e saturação suave
    nucleo = np.hanning(9)
    sinal = np.convolve(sinal, nucleo / nucleo.sum(), mode="same")
    sinal = np.tanh(1.6 * sinal) + alivio
    # estéreo: bancada A à esquerda, B à direita (explosões alternam)
    lado = np.where(idx % 2 == 0, 0.62, 0.38)
    esq = sinal * (0.6 + 0.4 * lado * ligado + (1 - ligado) * 0.2)
    dir_ = sinal * (0.6 + 0.4 * (1 - lado) * ligado + (1 - ligado) * 0.2)
    est = np.stack([esq, dir_], axis=1)
    rampa = int(0.05 * taxa)
    est[:rampa] *= np.linspace(0, 1, rampa)[:, None]
    est[-int(0.4 * taxa):] *= np.linspace(1, 0, int(0.4 * taxa))[:, None]
    est = est / (np.abs(est).max() + 1e-9) * 0.89
    dados = (est * 32767).astype("<i2").tobytes()
    import os
    os.makedirs(os.path.dirname(caminho) or ".", exist_ok=True)
    with wave.open(caminho, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(taxa)
        w.writeframes(dados)
    return caminho


def _nos_fumaca(mat, fps):
    """Material de volume da fumaça: ruído que corre para trás e sobe, mais fraco na ponta."""
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    N = nt.nodes.new
    saida = N("ShaderNodeOutputMaterial")
    vol = N("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (0.82, 0.82, 0.84, 1.0)
    vol.inputs["Anisotropy"].default_value = 0.3
    nt.links.new(vol.outputs["Volume"], saida.inputs["Volume"])
    coord = N("ShaderNodeTexCoord")
    mapa = N("ShaderNodeMapping")
    nt.links.new(coord.outputs["Object"], mapa.inputs["Vector"])
    # o ruído "anda" com o tempo (driver no quadro): parece fumaça saindo
    fc = mapa.inputs["Location"].driver_add("default_value", 1)
    fc.driver.expression = f"-frame/{fps}*0.9"
    fcz = mapa.inputs["Location"].driver_add("default_value", 2)
    fcz.driver.expression = f"-frame/{fps}*0.25"
    ruido = N("ShaderNodeTexNoise")
    ruido.noise_dimensions = "4D"
    ruido.inputs["Scale"].default_value = 9.0
    ruido.inputs["Detail"].default_value = 4.0
    ruido.inputs["Roughness"].default_value = 0.6
    fw = ruido.inputs["W"].driver_add("default_value")
    fw.driver.expression = f"frame/{fps}*0.6"
    nt.links.new(mapa.outputs["Vector"], ruido.inputs["Vector"])
    rampa = N("ShaderNodeMapRange")
    rampa.inputs["From Min"].default_value, rampa.inputs["From Max"].default_value = 0.38, 0.66
    nt.links.new(ruido.outputs["Fac"], rampa.inputs["Value"])
    # some com a distância da ponta (comprimento do vetor das coordenadas do objeto)
    dist = N("ShaderNodeVectorMath")
    dist.operation = "LENGTH"
    nt.links.new(coord.outputs["Object"], dist.inputs[0])
    some = N("ShaderNodeMapRange")
    some.inputs["From Min"].default_value, some.inputs["From Max"].default_value = 0.05, 0.75
    some.inputs["To Min"].default_value, some.inputs["To Max"].default_value = 1.0, 0.0
    nt.links.new(dist.outputs["Value"], some.inputs["Value"])
    m1 = N("ShaderNodeMath")
    m1.operation = "MULTIPLY"
    nt.links.new(rampa.outputs["Result"], m1.inputs[0])
    nt.links.new(some.outputs["Result"], m1.inputs[1])
    forca = N("ShaderNodeValue")
    forca.name = forca.label = "Forca_Fumaca"
    m2 = N("ShaderNodeMath")
    m2.operation = "MULTIPLY"
    nt.links.new(m1.outputs["Value"], m2.inputs[0])
    nt.links.new(forca.outputs["Value"], m2.inputs[1])
    nt.links.new(m2.outputs["Value"], vol.inputs["Density"])
    return forca


def fumaca_escape(pontas, segundos=15, fps=30, perfil=PERFIL_SHOW, direcao=(0, 1, 0), col="Fumaca", inicio=1):
    """
    Fumaça saindo de cada ponta de escape (lista de (x, y, z) mm): um "funil" de volume que vai para
    'direcao', sobe e se abre, com ruído animado. A quantidade de fumaça segue o perfil de rpm
    (baforada forte quando o motor pega e quando acelera). Leve: não precisa simular nem assar.
    """
    c = bpy.data.collections.get(col) or bpy.data.collections.new(col)
    if c.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(c)
    for o in list(c.objects):
        dados = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        if dados is not None and dados.users == 0:
            bpy.data.meshes.remove(dados)
    mat = bpy.data.materials.get("Fumaca_Escape") or bpy.data.materials.new("Fumaca_Escape")
    forca = _nos_fumaca(mat, fps)
    d = Vector(direcao).normalized()
    sobe = Vector((0, 0, 1))
    feitos = []
    for i, p in enumerate(pontas):
        cu = bpy.data.curves.new(f"_pluma{i}", "CURVE")
        cu.dimensions = "3D"
        cu.bevel_mode, cu.bevel_depth, cu.bevel_resolution, cu.use_fill_caps = "ROUND", 0.028, 3, True
        cu.resolution_u = 8
        sp = cu.splines.new("BEZIER")
        trilha = [(0, 0, 1.0), (130, 10, 1.6), (320, 60, 2.8), (520, 170, 4.4), (720, 340, 6.0)]
        sp.bezier_points.add(len(trilha) - 1)
        for bp, (adiante, alto, raio) in zip(sp.bezier_points, trilha):
            bp.co = d * mm(adiante) + sobe * mm(alto)
            bp.radius = raio
            bp.handle_left_type = bp.handle_right_type = "AUTO"
        tmp = bpy.data.objects.new("_pluma", cu)
        c.objects.link(tmp)
        dg = bpy.context.evaluated_depsgraph_get()
        dg.update()
        malha = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg), depsgraph=dg)
        bpy.data.objects.remove(tmp, do_unlink=True)
        bpy.data.curves.remove(cu)
        o = bpy.data.objects.new(f"Fumaca_{i + 1}", malha)
        c.objects.link(o)
        o.location = _vec_mm(p)
        o.data.materials.append(mat)
        feitos.append(o.name)
    # quantidade de fumaça no tempo: 0 antes de pegar, baforada na partida, mais quando acelera
    total = int(round(segundos * fps))
    k = segundos / perfil[-1][0]
    for f in range(0, total + 1, 3):
        t = f / fps
        rpm = _rpm_em(t, perfil, segundos)
        if t < IGNICAO_S * k:
            v = 0.0
        else:
            dt = t - IGNICAO_S * k
            v = 22.0 + 90.0 * math.exp(-dt / 0.7) + 50.0 * max(0.0, (rpm - 900) / 5400)
        forca.outputs[0].default_value = v
        forca.outputs[0].keyframe_insert("default_value", frame=inicio + f)
    return feitos


def _tirar_chaves_visibilidade(o):
    ad = o.animation_data
    if ad is None or ad.action is None:
        return
    act = ad.action
    if hasattr(act, "layers"):
        slot = getattr(ad, "action_slot", None)
        for camada in act.layers:
            for faixa in camada.strips:
                cb = faixa.channelbag(slot) if slot is not None else None
                if cb is not None:
                    for fc in [f for f in cb.fcurves if f.data_path.startswith("hide_")]:
                        cb.fcurves.remove(fc)
    else:
        for fc in [f for f in act.fcurves if f.data_path.startswith("hide_")]:
            act.fcurves.remove(fc)


def _chave_visivel(o, quadro_n, visivel):
    o.hide_render = not visivel
    o.hide_viewport = not visivel
    o.keyframe_insert("hide_render", frame=quadro_n)
    o.keyframe_insert("hide_viewport", frame=quadro_n)


def _chaves_rapidas(o, caminho, indice, quadros, valores):
    """Grava muitas chaves de uma vez (bem mais rápido que keyframe_insert em cada quadro).
    'o' pode ser objeto ou dado (luz); 'indice' None para propriedade simples."""
    if indice is None:
        o.keyframe_insert(caminho, frame=quadros[0])
    else:
        o.keyframe_insert(caminho, index=indice, frame=quadros[0])
    ad = o.animation_data
    act = ad.action
    fcs = []
    if hasattr(act, "layers"):
        for camada in act.layers:
            for faixa in camada.strips:
                cb = faixa.channelbag(ad.action_slot)
                if cb is not None:
                    fcs.extend(cb.fcurves)
    else:
        fcs = list(act.fcurves)
    fc = next(f for f in fcs if f.data_path == caminho and (indice is None or f.array_index == indice))
    fc.keyframe_points.clear()
    fc.keyframe_points.add(len(quadros))
    co = []
    for q, v in zip(quadros, valores):
        co += [q, v]
    fc.keyframe_points.foreach_set("co", co)
    fc.keyframe_points.foreach_set("interpolation", [1] * len(quadros))     # 1 = LINEAR
    fc.update()


def _giro_por_quadro(virabrequim="Virabrequim"):
    vira = obj(virabrequim)
    fc = next((f for f in curvas(vira) if f.data_path == "rotation_euler" and f.array_index == 1), None)
    cena = bpy.context.scene
    q = list(range(cena.frame_start, cena.frame_end + 1))
    if fc is None:
        return q, [0.0] * len(q)
    return q, [math.degrees(fc.evaluate(x)) for x in q]


def animar_valvulas_v8(virabrequim="Virabrequim", centro=(0, 0, 150), curso=86, entre_centros=145):
    """
    Faz o TREM DE VÁLVULAS trabalhar e a COMBUSTÃO acontecer, quadro a quadro, seguindo o giro do virabrequim
    (rode depois de animar o motor). Tuchos sobem nos cames, varetas empurram os balancins, válvulas abrem e
    fecham; a chama de cada cilindro acende logo depois do PMS de explosão e acompanha o pistão descendo.
    Usa as peças e propriedades criadas pela mcp3d (comando_valvulas_v8, chamas_v8).
    """
    import mcp3d as m3
    V = m3.VALV
    quadros, giros = _giro_por_quadro(virabrequim)
    C0 = Vector(centro)
    zc = V["z_comando"]
    pecas = [o for o in bpy.data.objects if o.get("valv_papel")]
    for o in pecas:
        o.animation_data_clear()
    braco_v, braco_p = V["piv_lado"], V["push_lado"] - V["piv_lado"]
    for o in pecas:
        ang, yv, bico, dentro = o["valv_ang"], o["valv_y"], o["valv_bico"], o["valv_dentro"]
        u = _direcao(ang)
        papel = o["valv_papel"]
        hs = [m3.levante_tucho(bico + g / 2.0, ang) + 0.4 for g in giros]    # o comando gira a metade (+ folga)
        psi = [math.asin(min(0.95, max(0.0, h - 0.4 - V["r_base"]) / braco_p)) for h in hs]
        if papel == "tucho":
            pos = [Vector((0, yv, zc)) + u * h for h in hs]
            for i in range(3):
                _chaves_rapidas(o, "location", i, quadros, [mm(p[i]) for p in pos])
        elif papel == "balancim":
            _chaves_rapidas(o, "rotation_euler", 1, quadros, [math.radians(ang) - dentro * p for p in psi])
        elif papel == "valvula":
            base = m3._ponto_banco(ang, yv, V["s_ponta_valv"], 0, centro)
            pos = [base - u * (braco_v * math.sin(p)) for p in psi]
            for i in range(3):
                _chaves_rapidas(o, "location", i, quadros, [mm(p_[i]) for p_ in pos])
        elif papel == "vareta":
            topo = [Vector((0, yv, zc)) + u * (h + V["tucho_comp"] - 4) for h in hs]
            ponta = [m3._ponto_banco(ang, yv, V["s_balancim"] - 4 + braco_p * math.sin(p),
                                     dentro * (V["piv_lado"] + braco_p * math.cos(p)), centro) for p in psi]
            for i in range(3):
                _chaves_rapidas(o, "location", i, quadros, [mm(t[i]) for t in topo])
            _chaves_rapidas(o, "rotation_euler", 1, quadros,
                            [math.atan2((b - t).x, (b - t).z) for t, b in zip(topo, ponta)])
    # chamas: acendem nos 90° depois do PMS de explosão; altura = do pistão até a câmara
    for o in [o for o in bpy.data.objects if o.get("chama_cil")]:
        nome = o["chama_cil"]
        ang = -45.0 if nome[0] == "A" else 45.0
        moente = [0, 180, 180, 0][int(nome[1]) - 1]
        pms = V["pms"][nome]
        brilho, altura = [], []
        for g in giros:
            fase = (g - pms) % 720.0
            brilho.append(math.exp(-fase / 22.0) if fase < 90 else 0.0)
            C = C0.copy()
            M = C + _direcao(moente + g) * (curso / 2)
            pino, _ = _pino_e_biela(C, M, ang, entre_centros)
            s_pino = (pino - C).dot(_direcao(ang))
            altura.append(max(0.5, (V["s_sede"] - 1) - (s_pino + 30)))
        if o.type == "MESH":
            _chaves_rapidas(o, '["chama"]', None, quadros, brilho)
            _chaves_rapidas(o, "scale", 2, quadros, altura)
        else:
            o.data.animation_data_clear()
            _chaves_rapidas(o.data, "energy", None, quadros, [60.0 * b for b in brilho])
    return {"pecas": len(pecas), "quadros": len(quadros)}


def conferir_valvulas_v8(passo=3):
    """Confere, quadro a quadro, se alguma VÁLVULA encosta num PISTÃO e se algum TUCHO entra no CAME.
    Imprime e devolve a lista de problemas (vazia = tudo certo)."""
    from mathutils.bvhtree import BVHTree
    cena = bpy.context.scene
    valvulas = [o for o in bpy.data.objects if o.get("valv_papel") == "valvula"]
    tuchos = [o for o in bpy.data.objects if o.get("valv_papel") == "tucho"]
    pistoes = [o for o in bpy.data.objects if o.name.endswith("_Pistao")]
    if "Comando_Valvulas" not in bpy.data.objects:
        print("[valvulas] não há trem de válvulas no arquivo — rode mcp3d.oficina_biturbo_v8() da skill de "
              "modelagem 1.7 ou mais nova")
        return []
    cmd = obj("Comando_Valvulas")
    probs = []
    for q in range(cena.frame_start, cena.frame_end + 1, passo):
        cena.frame_set(q)
        dg = bpy.context.evaluated_depsgraph_get()

        def arv(o):
            ev = o.evaluated_get(dg)
            me = ev.to_mesh()
            t = BVHTree.FromPolygons([o.matrix_world @ v.co for v in me.vertices], [tuple(p.vertices) for p in me.polygons])
            ev.to_mesh_clear()
            return t
        ap = {p.name: arv(p) for p in pistoes}
        for v in valvulas:
            tv = arv(v)
            for n, tp in ap.items():
                if tv.overlap(tp):
                    probs.append((q, v.name, n))
        tc = arv(cmd)
        for t in tuchos:
            if t.name and arv(t).overlap(tc):
                probs.append((q, t.name, "Comando_Valvulas"))
    print(f"[valvulas] {len(probs)} problema(s)" + (" → OK" if not probs else " → VERIFICAR"), probs[:10])
    return probs


def _excluir_colecao(cena, nome, excluir=True):
    """Liga/desliga uma coleção só nesta cena (exclude do View Layer), sem mexer nas outras cenas."""
    def busca(lc):
        if lc.collection.name == nome:
            return lc
        for f in lc.children:
            r = busca(f)
            if r:
                return r
    for vl in cena.view_layers:
        lc = busca(vl.layer_collection)
        if lc:
            lc.exclude = excluir


def _rotulo(nome, texto, cam, colecao, canto=(-1, 1), tamanho=0.055):
    """Texto preso na câmera, no canto da imagem (ex.: ANTES / DEPOIS)."""
    o = bpy.data.objects.get(nome)
    if o is not None:
        bpy.data.objects.remove(o, do_unlink=True)
    cu = bpy.data.curves.new(nome, "FONT")
    cu.body, cu.size, cu.extrude = texto, tamanho, 0.002
    cu.align_x = "LEFT" if canto[0] < 0 else "RIGHT"
    o = bpy.data.objects.new(nome, cu)
    colecao.objects.link(o)
    mat = bpy.data.materials.get("Rotulo_Branco") or bpy.data.materials.new("Rotulo_Branco")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = 3.0
    sa = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs["Emission"], sa.inputs["Surface"])
    mat.diffuse_color = (1, 1, 1, 1)
    o.data.materials.append(mat)
    o.parent = cam
    o.matrix_parent_inverse = Matrix.Identity(4)
    # a 1 m da câmera; canto proporcional ao campo de visão (vertical 9:16)
    larg = 1.0 * 18.0 / cam.data.lens * (9 / 16)
    alt = 1.0 * 18.0 / cam.data.lens
    o.location = (canto[0] * (larg - 0.04), canto[1] * (alt - 0.12), -1.0)
    return o


def antes_e_depois(inicio_s=3.0, fim_s=5.5, linha=True, rotulos=True, nome="V8_antes_depois"):
    """
    Vídeo ANTES × DEPOIS do render num Ctrl+F12 só:
      • cria a cena "Antes" (mesmos objetos, ligada à cena principal) renderizada em WORKBENCH: maquete
        cinza com sombras de cavidade e contorno — o "antes";
      • a cena principal continua em EEVEE com materiais, luz, fumaça e chamas — o "depois";
      • o COMPOSITOR junta as duas com uma LINHA BRANCA que varre a tela da esquerda para a direita entre
        inicio_s e fim_s (antes à direita da linha, depois à esquerda), com os rótulos ANTES/DEPOIS;
      • mesmo som, mesma câmera; saída em //video/<nome>_reels.mp4.
    Rode DEPOIS do video_vitrine_v8. Para voltar ao vídeo normal: antes_e_depois_desligar().
    """
    import os
    cena = bpy.context.scene
    fps = cena.render.fps
    q0, q1 = 1 + round(inicio_s * fps), 1 + round(fim_s * fps)
    ant = bpy.data.scenes.get("Antes")
    if ant is not None:
        bpy.data.scenes.remove(ant)
    ant = cena.copy()                     # mesma câmera e os mesmos objetos (coleções ligadas, não copiadas)
    ant.name = "Antes"
    ant.render.engine = "BLENDER_WORKBENCH"
    sh = ant.display.shading
    sh.light, sh.color_type = "STUDIO", "SINGLE"
    sh.single_color = (0.78, 0.78, 0.76)
    sh.show_cavity, sh.cavity_type = True, "BOTH"
    sh.show_object_outline = True
    sh.show_shadows = True
    ant.render.use_motion_blur = False
    if ant.sequence_editor:
        ant.sequence_editor_clear()                        # o som fica só na cena principal
    for nome_c in ("Fumaca", "Combustao", "Estudio"):
        _excluir_colecao(ant, nome_c, True)
    # rótulos: cada um numa coleção que só aparece na sua cena
    cam = cena.camera
    for cena_r, nome_col, texto, canto in ((ant, "Rotulo_Antes", "ANTES", (1, 1)), (cena, "Rotulo_Depois", "DEPOIS", (-1, 1))):
        col = bpy.data.collections.get(nome_col) or bpy.data.collections.new(nome_col)
        for c_ in (cena.collection, ant.collection):
            if col.name in c_.children:
                c_.children.unlink(col)
        if rotulos:
            cena_r.collection.children.link(col)
            _rotulo(f"Texto_{texto.title()}", texto, cam, col, canto)
    # compositor: depois (principal) | antes (Workbench), linha branca entre eles
    ng = bpy.data.node_groups.get("Antes_Depois") or bpy.data.node_groups.new("Antes_Depois", "CompositorNodeTree")
    ng.nodes.clear()
    if not any(i.in_out == "OUTPUT" for i in ng.interface.items_tree):
        ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    N = ng.nodes.new
    r_dep = N("CompositorNodeRLayers"); r_dep.scene = cena
    r_ant = N("CompositorNodeRLayers"); r_ant.scene = ant
    corte = N("CompositorNodeSplit")
    corte.inputs["Rotation"].default_value = math.radians(90)
    ng.links.new(r_dep.outputs["Image"], corte.inputs[2])
    ng.links.new(r_ant.outputs["Image"], corte.inputs[3])
    saida = N("NodeGroupOutput")
    if linha:
        mascara = N("CompositorNodeBoxMask")
        mascara.inputs["Size"].default_value = (0.009, 2.0)
        branco = N("CompositorNodeRGB")
        branco.outputs[0].default_value = (1, 1, 1, 1)
        sobre = N("CompositorNodeAlphaOver")
        ng.links.new(corte.outputs["Image"], sobre.inputs["Background"])
        ng.links.new(branco.outputs[0], sobre.inputs["Foreground"])
        ng.links.new(mascara.outputs["Mask"], sobre.inputs["Factor"])
        ng.links.new(sobre.outputs["Image"], saida.inputs[0])
    else:
        ng.links.new(corte.outputs["Image"], saida.inputs[0])
    cena.compositing_node_group = ng
    cena.render.use_compositing = True
    cena.render.use_sequencer = True           # o som (no sequenciador) entra no MP4
    # a linha anda da esquerda (tudo "antes") para a direita (tudo "depois")
    for q, x in ((1, -0.02), (q0, -0.02), (q1, 1.02)):
        corte.inputs["Position"].default_value = (x, 0.5)
        corte.inputs["Position"].keyframe_insert("default_value", frame=q)
        if linha:
            mascara.inputs["Position"].default_value = (x, 0.5)
            mascara.inputs["Position"].keyframe_insert("default_value", frame=q)
    base = bpy.path.abspath("//video") if bpy.data.filepath else os.path.join(os.path.expanduser("~"), "video_v8")
    os.makedirs(base, exist_ok=True)
    cena.render.filepath = os.path.join(base, f"{nome}_reels.mp4")
    return {"video": cena.render.filepath, "antes": f"{inicio_s}s → {fim_s}s", "cena_antes": ant.name}


def antes_e_depois_desligar():
    """Volta ao vídeo normal (sem a cena Antes e sem o compositor)."""
    cena = bpy.context.scene
    cena.render.use_compositing = False
    cena.compositing_node_group = None
    for n in ("Antes",):
        if n in bpy.data.scenes:
            bpy.data.scenes.remove(bpy.data.scenes[n])
    for n in ("Rotulo_Depois", "Rotulo_Antes"):
        col = bpy.data.collections.get(n)
        if col:
            for o in list(col.objects):
                bpy.data.objects.remove(o, do_unlink=True)
            bpy.data.collections.remove(col)
    import os
    cena.render.filepath = os.path.join(os.path.dirname(cena.render.filepath), "V8_biturbo_reels.mp4")
    return "ok"


# Roteiro da "pessoa filmando" (s, ângulo em volta do motor em graus, distância mm, altura mm).
# Ângulo 0 = de frente; 90 = lado direito (B). Valores para o vídeo de 15 s (esticados para outra duração).
ROTEIRO_MAO = [(0.0, 120, 2100, 780), (3.5, 60, 1900, 760), (6.0, 18, 1700, 720), (7.2, 2, 1500, 680),
               (8.6, -6, 1250, 620), (10.8, -16, 1220, 610), (12.4, -95, 1250, 640), (14.0, -122, 1300, 680),
               (15.0, -135, 1900, 800)]
# para onde a "pessoa" aponta (deslocamento do alvo em mm): pistões, depois o CÂMBIO aberto
ALVO_MAO = [(0.0, 0, 0, 0), (7.0, 0, 0, 0), (8.6, 0, -60, 30), (10.8, 0, -60, 30), (12.4, 0, 250, 20),
            (14.0, 0, 280, 10), (15.0, 0, 120, 0)]
ABRE_FECHA_MAO = (7.4, 14.3)          # a frente (e a tampa do câmbio) somem e voltam


def camera_na_mao(alvo=(0, 400, 120), roteiro=ROTEIRO_MAO, segundos=15, fps=30, lente=26, tremor=1.0,
                  passo_s=0.55, fstop=4.0):
    """
    Câmera de "pessoa filmando com o celular": anda em volta do 'alvo' seguindo o roteiro (para, chega
    perto, se afasta), com TREMOR de mão (ruído na rotação), balanço do PASSO (sobe e desce) e foco no
    motor (fundo levemente desfocado). Hierarquia: Mao_Pivo (gira em Z) → Mao_Base (distância/altura,
    mira no Mao_Alvo) → câmera (só o tremor). Rodar de novo refaz.
    """
    cena = bpy.context.scene
    k = segundos / roteiro[-1][0]

    def vazio(nome):
        o = bpy.data.objects.get(nome) or bpy.data.objects.new(nome, None)
        if o.name not in cena.collection.objects:
            cena.collection.objects.link(o)
        o.animation_data_clear()
        o.constraints.clear()
        o.parent = None
        return o
    piv, base, mira = vazio("Mao_Pivo"), vazio("Mao_Base"), vazio("Mao_Alvo")
    piv.location = mira.location = _vec_mm(alvo)
    base.parent = piv
    base.matrix_parent_inverse = Matrix.Identity(4)
    tr = base.constraints.new("TRACK_TO")
    tr.target, tr.track_axis, tr.up_axis = mira, "TRACK_NEGATIVE_Z", "UP_Y"
    for t, ang, dist, alt in roteiro:
        q = 1 + round(t * k * fps)
        chave(piv, q, rot=(0, 0, ang))
        chave(base, q, local=(0, -dist, alt))
    interpolacao([piv, base], "BEZIER")
    # a mira segue o roteiro (motor → pistões → câmbio aberto) e passeia um pouco
    for t, dx, dy, dz in ALVO_MAO:
        chave(mira, 1 + round(t * k * fps), local=(alvo[0] + dx, alvo[1] + dy, alvo[2] + dz))
    interpolacao(mira, "BEZIER")
    cam = cena.camera
    if cam is None:
        cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
        cena.collection.objects.link(cam)
        cena.camera = cam
    cam.animation_data_clear()
    cam.constraints.clear()
    cam.parent = base
    cam.matrix_parent_inverse = Matrix.Identity(4)
    cam.location = (0, 0, 0)
    cam.rotation_euler = (0, 0, 0)
    cam.data.lens, cam.data.clip_start = lente, 0.01
    cam.data.dof.use_dof = True
    cam.data.dof.focus_object = mira
    cam.data.dof.aperture_fstop = fstop
    # tremor: ruído na rotação (graus pequenos) e na posição; passo: seno na altura
    cam.keyframe_insert("rotation_euler", frame=1)
    cam.keyframe_insert("location", frame=1)
    for fc in curvas(cam):
        if fc.data_path == "rotation_euler":
            md = fc.modifiers.new("NOISE")
            md.scale, md.strength = 16, (0.016 if fc.array_index < 2 else 0.008) * tremor
            md.phase = 7 + 11 * fc.array_index
        elif fc.data_path == "location":
            md = fc.modifiers.new("NOISE")
            md.scale, md.strength = 24, 0.006 * tremor
            md.phase = 3 + 5 * fc.array_index
            if fc.array_index == 1:                    # eixo "para cima" da câmera: balanço do passo
                g = fc.modifiers.new("FNGENERATOR")
                g.function_type, g.use_additive = "SIN", True
                g.amplitude = 0.0035 * tremor
                g.phase_multiplier = 2 * math.pi / (passo_s * fps)
    return cam


def video_vitrine_v8(formato="reels", segundos=15, fps=30, pasta="//video", nome="V8_biturbo", camera="mao",
                     alvo=(0, 400, 60), raio=None, altura=None, lente=30, abrir=True, amostras=32,
                     esconder_ao_abrir=("Carcaca_Frente", "Radiador"),
                     pecas_frente=("Polia", "Polia_Bomba", "Polia_Alternador", "Correia", "Bomba_Agua", "Alternador")):
    """
    Prepara o VÍDEO VITRINE (não renderiza — quem renderiza é você, com Ctrl+F12, depois de fechar o Ollama):
      • motor com rotação de show: partida, marcha lenta, duas aceleradas (animar_motor_rpm);
      • camera="mao": pessoa filmando com o celular (anda, para, chega perto, treme) — camera_na_mao;
        camera="orbita": UMA volta completa perfeita (começa e termina igual: bom para repetir);
      • quando a câmera passa pela frente, a carcaça da frente, o radiador e a correia somem (corte) e
        aparecem pistões, bielas, virabrequim e as engrenagens do câmbio;
      • fumaça saindo das ponteiras (Ponteira_A/B dos turbos) e SOM de V8 sincronizado (WAV no sequenciador);
      • saída MP4 H.264 + AAC. formato="reels" (1080×1920, vertical) ou "horizontal" (1920×1080).
    Devolve um resumo com o caminho do vídeo e o tempo estimado.
    """
    cena = bpy.context.scene
    total = int(round(segundos * fps))
    cena.render.fps = fps
    cena.frame_start, cena.frame_end = 1, total
    # motor
    angs = [0, 180, 180, 0]
    info = animar_motor_rpm(cilindros_por_nome(angs), segundos, fps)
    if any(o.get("valv_papel") for o in bpy.data.objects):
        info["valvulas"] = animar_valvulas_v8()
    vertical = formato == "reels"
    if camera == "mao":
        cam = camera_na_mao(alvo=(alvo[0], alvo[1], alvo[2] + 60), segundos=segundos, fps=fps,
                            lente=26 if vertical else 24)
        k_ = segundos / ROTEIRO_MAO[-1][0]
        q_abre, q_fecha = (1 + round(s_ * k_ * fps) for s_ in ABRE_FECHA_MAO)
    else:
        # câmera: uma volta, começando pelo lado direito; o corte acontece com a câmera na frente
        raio = raio or (2300 if vertical else 1900)
        altura = altura or (900 if vertical else 700)
        cam = orbita_camera(centro=alvo, raio=raio, altura=altura, inicio=1, periodo=total, lente=lente)
        piv = obj("Orbita_Pivo")
        piv.rotation_euler = (0, 0, math.radians(90))
        limpar_animacao(piv)
        chave(piv, 1, rot=(0, 0, 90))
        chave(piv, total + 1, rot=(0, 0, 450))
        interpolacao(piv, "LINEAR")
        # corte quando a câmera está entre -60° e +60° da frente (pivô de 300° a 420°)
        q_abre = 1 + int(total * (300 - 90) / 360)
        q_fecha = 1 + int(total * (420 - 90) / 360)
    cam.data.sensor_fit = "AUTO"
    if abrir:
        objs = [o for nome_c in esconder_ao_abrir if nome_c in bpy.data.collections
                for o in bpy.data.collections[nome_c].all_objects]
        objs += [bpy.data.objects[n] for n in pecas_frente if n in bpy.data.objects]
        for o in objs:
            _tirar_chaves_visibilidade(o)          # rodar de novo não acumula chaves velhas
            _chave_visivel(o, 1, True)
            _chave_visivel(o, q_abre, False)
            _chave_visivel(o, q_fecha, True)
            for fc in curvas(o):
                if fc.data_path in ("hide_render", "hide_viewport"):
                    for k_ in fc.keyframe_points:
                        k_.interpolation = "CONSTANT"
    # fumaça nas ponteiras dos turbos
    pontas = [tuple(o["ponta_escape"]) for o in bpy.data.objects if "ponta_escape" in o.keys()]
    fumaca_escape(pontas, segundos, fps)
    # som
    import os
    base = bpy.path.abspath(pasta) if bpy.data.filepath else os.path.join(os.path.expanduser("~"), "video_v8")
    os.makedirs(base, exist_ok=True)
    wav = som_motor_v8(os.path.join(base, f"{nome}_som.wav"), segundos)
    se = cena.sequence_editor or cena.sequence_editor_create()
    for s_ in [s_ for s_ in se.strips if s_.name.startswith("Som_V8")]:
        se.strips.remove(s_)
    se.strips.new_sound("Som_V8", wav, channel=1, frame_start=1)
    # render: EEVEE, desfoque de movimento, volumes, MP4 com áudio
    motor_render("EEVEE")
    ee = cena.eevee
    for attr, val in (("taa_render_samples", amostras), ("use_raytracing", True), ("volumetric_tile_size", "8"),
                      ("volumetric_samples", 64), ("volumetric_end", 30.0)):
        if hasattr(ee, attr):
            setattr(ee, attr, val)
    cena.render.use_motion_blur = True
    if hasattr(cena.render, "motion_blur_shutter"):
        cena.render.motion_blur_shutter = 0.5
    w_, h_ = (1080, 1920) if vertical else (1920, 1080)
    cena.render.resolution_x, cena.render.resolution_y, cena.render.resolution_percentage = w_, h_, 100
    ims = cena.render.image_settings
    if "media_type" in ims.bl_rna.properties:
        ims.media_type = "VIDEO"
    else:
        ims.file_format = "FFMPEG"
    ff = cena.render.ffmpeg
    ff.format, ff.codec, ff.constant_rate_factor = "MPEG4", "H264", "HIGH"
    ff.audio_codec, ff.audio_bitrate, ff.audio_channels, ff.audio_mixrate = "AAC", 192, "STEREO", 44100
    video = os.path.join(base, f"{nome}_{formato}.mp4")
    cena.render.filepath = video
    # TEM que ficar ligado: o som mora no sequenciador e, desligado, o MP4 sai MUDO.
    # Como ele só tem som (nenhuma imagem), a imagem continua vindo da cena 3D + compositor.
    cena.render.use_sequencer = True
    quadro(1)
    return {"video": video, "som": wav, "quadros": total, "fps": fps, "resolucao": f"{w_}x{h_}",
            "motor": info, "estimativa": f"~{total * 1.5 / 60:.0f}–{total * 3 / 60:.0f} min no EEVEE"}


# ============================================================
# 8. AJUDA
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
EXPORTAR exportar(caminho.fbx|.glb, colecao_ou_lista)   (1 clipe só — pronto para Unity/web)
VÍDEO    video_vitrine_v8(formato="reels"|"horizontal", camera="mao"|"orbita") · camera_na_mao(alvo) · animar_motor_rpm(cilindros, segundos)
         som_motor_v8(caminho.wav, segundos) · fumaca_escape(pontas, segundos)   (receita 8)
ANTES×DEPOIS antes_e_depois(inicio_s, fim_s) · antes_e_depois_desligar()   (receita 9)"""
