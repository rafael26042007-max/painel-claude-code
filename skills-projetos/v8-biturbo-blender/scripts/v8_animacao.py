"""
v8_animacao.py — parte do projeto "V8 biturbo na oficina": vídeo vitrine (Reels) com rotação de show,
som de V8 sintetizado, fumaça, câmera na mão, válvulas animadas e antes × depois. Saiu da anim3d 1.5.1.

Precisa da anim3d GERAL (skill blender-mcp-animacao) carregada antes, e do V8 montado com a
mcp3d + v8_modelagem. Use:  import v8_animacao as va   →   va.video_vitrine_v8(formato="reels")
"""
import math
import sys

import bpy
from mathutils import Matrix, Vector

if "anim3d" not in sys.modules:
    raise ImportError("Carregue antes a anim3d da skill blender-mcp-animacao (Etapa 0 do SKILL.md).")
from anim3d import *  # noqa: F401,F403  (funções gerais: chave, curvas, quadro...)
from anim3d import _direcao, _origem_no_eixo, _pino_e_biela, _vec_mm  # noqa: F401

VERSAO = "1.0"

# ============================================================
# 1. VÍDEO VITRINE DO V8: rotação variável, som, fumaça, câmera, Reels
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
    Usa as peças e propriedades criadas pela v8_modelagem (comando_valvulas_v8, chamas_v8).
    """
    if "v8_modelagem" not in sys.modules:
        raise ImportError("Carregue antes a v8_modelagem (Etapa 0 do SKILL.md).")
    import v8_modelagem as m3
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
        print("[valvulas] não há trem de válvulas no arquivo — rode v8_modelagem.oficina_biturbo_v8() "
              "(receita 2 da skill v8-biturbo-blender)")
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
# 2. AJUDA
# ============================================================
def ajuda():
    return f"""v8_animacao {VERSAO} carregado (usa a anim3d).
VÍDEO    video_vitrine_v8(formato="reels"|"horizontal", camera="mao"|"orbita") · camera_na_mao(alvo)
         animar_motor_rpm(cilindros, segundos) · som_motor_v8(caminho.wav, segundos) · fumaca_escape(pontas, segundos)
VÁLVULAS animar_valvulas_v8() · conferir_valvulas_v8()                                   (receita 3)
ANTES×DEPOIS antes_e_depois(inicio_s, fim_s) · antes_e_depois_desligar()                 (receita 4)"""
