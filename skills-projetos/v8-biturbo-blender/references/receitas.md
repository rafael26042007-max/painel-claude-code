# Receitas do projeto V8 biturbo (Blender 5.3 + mcp3d/anim3d + módulos v8_*)

Receitas testadas no Blender 5.3. Antes, carregue as bibliotecas (SKILL.md, Etapa 0).
Funções gerais vêm de `m` (mcp3d) e `a` (anim3d); as do V8, de `v8` (v8_modelagem) e `va` (v8_animacao).

O V8 base (pistões, bielas, virabrequim e carcaça) vem das receitas 7 e 8 da skill blender-mcp-modelagem.

## Índice
1. Acabamento de render do V8: detalhes, coletores, polia, volante, materiais, chanfro e luz
2. V8 biturbo completo na oficina: periféricos, radiador, câmbio com engrenagens, turbos, cavalete
3. Vídeo vitrine do V8 para Instagram (Reels): rotação de show, som, fumaça, câmera e corte
4. Antes × depois do render (maquete cinza → render final, com linha que varre a tela)

---

## 1. Acabamento de render do V8: detalhes, peças que faltam, materiais, chanfro e luz

Pré-requisito: V8 das receitas 7 + 8 (carcaça já em duas metades, motor animado).
Tudo numa função só, que pode ser rodada de novo (apaga os detalhes antigos e refaz, sem duplicar).
Leva uns 15–30 s.

```python
import mcp3d as m
import v8_modelagem as v8
v8.acabamento_render_v8()      # detalhes + materiais + chanfro + luz + encostos + salvar
```

O que ela faz, em ordem (cada parte também existe sozinha):

| Etapa | Função | Resultado |
|---|---|---|
| Detalhes e peças novas | `detalhes_v8()` | juntas do cabeçote, flanges + 32 parafusos das tampas, aletas, tampa de óleo, nervuras e selos de latão no bloco, flange + parafusos + nervuras + bujão do cárter, 8 velas, 2 coletores de escape, coletor de admissão com borboleta, tampa da distribuição, **polia** e **volante** (presos ao virabrequim: giram junto) |
| Materiais | `materiais_v8()` | materiais procedurais (`MATERIAIS_RENDER`): ferro fundido, alumínio fundido/usinado/polido, aço forjado/polido/zincado, tinta vermelha com verniz, tinta preta, escape queimado, latão, borracha, junta |
| Chanfro igual | `acabamento_uniforme()` | Bevel de 3 segmentos em tudo (0,3–1,5 mm conforme o tamanho; quem tinha maior mantém), normais endurecidas, suave com bordas vivas a 30° |
| Luz | `estudio()` | coleção "Estudio": 3 luzes de área, chão escuro e fundo cinza (não mexe na câmera) |

Onde as peças ficam:
- `V8/Detalhes` e `V8/Coletores` — metade de trás dos detalhes fixos;
- `V8/Carcaca_Frente` — metade da frente (o que atravessa y = 173 é dividido; o que está todo na frente vai inteiro);
- `V8/Virabrequim` — `Polia` e `Volante` (filhos do virabrequim).

Esperado: `[encostos] 51 móveis × 42 fixos …: 0 encosto(s) → OK` e uns 410 mil triângulos no V8.

Opções: `acabamento_render_v8(estudio_luz=False)` (sem luz), `conferir=False` (pula encostos),
`estudio(forca=1.5)` (luz mais forte). Para trocar um material: edite `REGRAS_MATERIAL_V8` ou use
`m.aplicar_material("Polia", v8.material_render("aco_polido"))`.

Erro comum ao dividir peças de detalhe: peça feita de pedaços que se ATRAVESSAM (parafuso + arruela,
cano entrando no coletor) precisa de `dividir_frente_tras(..., sobrepostas=True)` — sem isso o boolean
some com pedaços inteiros. `detalhes_v8` já faz isso.


---

## 2. V8 biturbo completo na oficina

Pré-requisito: receitas 7 + 8 (motor animado, carcaça em duas metades). Uma chamada só, uns 20–40 s:

```python
import mcp3d as m
import v8_modelagem as v8
v8.oficina_biturbo_v8()
```

| Parte | Função | Coleção no V8 |
|---|---|---|
| Carcaça v2 (bloco com camisas aparentes e ressaltos, cabeçotes chanfrados com alojamento das velas, tampas fundidas com letreiro, cárter com poço) | `refazer_carcaca_v2()` · `letreiro_tampas()` | Bloco / Cabecotes / Tampas_Valvulas / Carter |
| Escape indo para os turbos (com parafusos nas flanges) | `detalhes_v8(turbo=True)` | Detalhes / Coletores |
| Distribuidor + 8 cabos de vela, correia + bomba d'água + alternador, motor de arranque, filtro de óleo | `perifericos_v8()` | Perifericos |
| Radiador, mangueiras, termostato, ventoinha | `radiador_v8()` | Radiador |
| Câmbio: sino em cone com flange parafusada, caixa com nervuras, tampa lateral, torre de engate com coifa, interruptor de ré com chicote, rabeta com flange e coxim; dentro: embreagem, eixos, 5 pares de engrenagens, sincronizadores e garfos | `cambio_v8()` | Transmissao (metade de cima em Carcaca_Frente) |
| Biturbo na frente (estilo Banks), intercooler em cima, downpipes e ponteiras | `turbos_v8()` | Turbos |
| Comando de válvulas (16 cames com fase certa), engrenagens 21:42 e corrente de distribuição, tuchos, varetas, balancins e válvulas com mola | `comando_valvulas_v8()` | Trem_Valvulas |
| Paredes e capas de mancal com parafusos, bomba de óleo com pescador | `mancais_bomba_oleo_v8()` | Bloco |
| Bicos injetores e flautas de combustível | `injetores_v8()` | Admissao |
| Chama da combustão em cada cilindro + luz laranja | `chamas_v8()` | Combustao |
| Oficina realista: paredes de bloco, porta de enrolar, vigas, elevador, guincho de motor, compressor, extintor, faixas no chão, bancada, armário, estante, pneus, tambor, cavalete com mãos-francesas e rodízios | `oficina()` | Oficina (fora do V8) |

O que gira, e como: polias, ventoinha, engrenagens, eixos e rotores dos turbos usam `girar_com(obj, razao)`
(DRIVER na rotação do virabrequim). Engrenagens: razão = −dentes_motora/dentes_movida, e a fase é acertada
por `_engrenagem_em_fase` (dente de uma no vão da outra). Embreagem, polia e volante são filhos do virabrequim.

Esperado: `[encostos] … 0 encosto(s) → OK`. A oficina esconde a coleção Estudio (luz da receita 1).

Dica de boolean (aprendida aqui): peças com faces no MESMO plano (fundo da carcaça = fundo do trilho, topo do
gomo = deck) deixam arestas abertas. Afaste 0,3–0,6 mm. Para muitas uniões, `_resolver` junta tudo e faz um
boolean só com auto-interseção.

**Trem de válvulas (receita 2):** `VALV` guarda a geometria (comando em z = 262, cames com raio base 24 e
levante 7, válvulas a ±24 mm do cilindro) e o **PMS de explosão** de cada cilindro (virabrequim plano:
B1 45°, A2 135°, B2 225°, A1 315°, B4 405°, A3 495°, B3 585°, A4 675°). Pico do escape 255° e da admissão
470° depois do PMS; o came gira a metade, então o bico do came = ângulo da bancada − pico/2.
As peças móveis só trabalham depois de `va.animar_valvulas_v8()` (v8_animacao) (o vídeo já chama).
Confira com `va.conferir_valvulas_v8()` (válvula × pistão, tucho × came).

---

## 3. Vídeo vitrine do V8 para Instagram (Reels)

Pré-requisito: V8 completo com oficina (receita 2: `v8.oficina_biturbo_v8()`).
Esta chamada só PREPARA o vídeo (uns 5 s). Quem renderiza é o usuário, com **Ctrl+F12**.

```python
import anim3d as a
import v8_animacao as va
print(va.video_vitrine_v8(formato="reels", segundos=15))     # "horizontal" = 1920×1080 (YouTube)
```

O que ela monta:
- **rotação de show** (`PERFIL_SHOW`): arranque, pega em 1,1 s, marcha lenta, acelerada curta, acelerada longa
  até 6300 rpm, volta à lenta. Na tela é "câmera lenta" (`voltas_visuais`), senão a 30 quadros/s vira borrão;
- **câmera** dá uma volta completa (começa e termina igual: o Reels repete sem emenda);
- **corte**: quando a câmera passa pela frente, `Carcaca_Frente` (inclui a tampa do câmbio), o radiador e a
  correia somem e aparecem pistões, bielas, virabrequim e engrenagens; depois voltam;
- **fumaça** de volume nas ponteiras (`fumaca_escape`), forte quando pega e quando acelera;
- **som** de V8 sintetizado no ritmo da rotação (`som_motor_v8` → WAV ao lado do .blend, no sequenciador);
- saída MP4 H.264 + AAC na pasta `video/` ao lado do .blend; EEVEE com desfoque de movimento.

Render (avise o usuário ANTES): feche Ollama/Painel e programas pesados (placa de vídeo dividida congela o
PC), deixe a vista 3D em Solid e use Render → Render Animation (Ctrl+F12). 450 quadros ≈ 10–25 min.

Com o trem de válvulas da modelagem (receita 2), o vídeo também anima **válvulas, tuchos,
varetas, balancins e a chama de cada cilindro** (`animar_valvulas_v8`), e a "pessoa filmando" mostra os pistões
pela frente e depois anda até o **câmbio aberto** (`ROTEIRO_MAO`, `ALVO_MAO`, `ABRE_FECHA_MAO`).
O som tem harmônicos das explosões (como um V8 de verdade num dinamômetro), ronco de admissão, assobio do
turbo e o "psssh tu-tu-tu" do alívio.


---

## 4. Antes × depois do render

Depois da receita 3 (`va.video_vitrine_v8`). Um Ctrl+F12 só faz as duas versões e junta:

```python
import anim3d as a
import v8_animacao as va
print(va.antes_e_depois(inicio_s=3.0, fim_s=5.5))     # a linha varre a tela entre 3 s e 5,5 s
```

- cria a cena **"Antes"** (mesmos objetos e câmera) em **Workbench**: maquete cinza com sombras e contorno;
  sem fumaça, sem chamas;
- a cena principal continua em EEVEE (o **depois**);
- o **compositor** junta as duas com uma **linha branca** que anda da esquerda para a direita, com os
  rótulos ANTES/DEPOIS presos na câmera;
- o som continua o mesmo; saída em `video/V8_antes_depois_reels.mp4`.

Voltar ao vídeo normal: `va.antes_e_depois_desligar()`.
Custo: cada quadro renderiza as duas cenas (o Workbench é bem rápido, uns 10% a mais de tempo).
