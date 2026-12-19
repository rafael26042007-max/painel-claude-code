---
name: kepra7-composicao
version: "1.0"
description: Use quando for PINTAR os biomas, espalhar vegetação, recursos e ruínas e dar o acabamento visual (névoa, céu, revisão por prints) ao mapa de Kepra-7 (Data Frontier) NA UNITY pelo unityMCP. Skill 3 de 3 do mapa: só depois da kepra7-relevo e da kepra7-erosao. Modelos 3D de cavernas e ruínas são da datafrontier-blender.
---

# Kepra-7: composição e acabamento do mapa (Unity)

Você vai transformar o relevo erodido de **Kepra-7** num mapa bonito e jogável no projeto Unity
**DataFrontier-Lab**, pelo **unityMCP** (MCP for Unity, http://localhost:8080/mcp).

Ordem das skills do mapa: **kepra7-relevo → kepra7-erosao → kepra7-composicao**.
Esta skill só roda **depois** das duas anteriores aprovadas.

## Antes de começar

- Tarefa grande: peça ao Dev para usar a conexão **Anthropic** (ela também consegue analisar prints).
- Unity aberta com o servidor do MCP ligado (**Ctrl+Shift+M → Start Server**).
- Limite com outras skills: aqui você **posiciona** cavernas e ruínas com marcadores. Os **modelos 3D** delas são feitos depois com a **datafrontier-blender** e exportados para `Assets/Modelos`.

## Como trabalhar com o Rafael

- Chame de Rafael ou Dev, em português.
- Trabalhe em **etapas**, pare ao fim de cada uma e espere "pode seguir".
- Antes de cada etapa, lembre ele de fazer **Check in** no Unity Version Control.
- Explique o porquê, comente o código e diga onde cada trecho entra. Em erro, tabela de erro antes da solução.
- Escreva **scripts do Editor** em C# (`Assets/Editor/Kepra7Mapa/`) e use o unityMCP para criar e rodar.
- **A palavra final sobre o que é bonito é do Rafael.** Você propõe, mostra prints e ajusta.

## Fatos do mapa

- 4096 x 4096 m, 4 x 4 tiles de 1024 m. X = leste, Z = norte, origem no canto sudoeste. Seed fixa **7**.
- Estilo visual: **industrial estilizado**, parecido com o Satisfactory. Natureza alienígena em contraste com as fábricas. Céu **lilás** de dia, **duas luas** à noite, vegetação que **brilha à noite**.
- Biomas em fatias em volta do Olho (0° = leste, anti-horário): Planície montanhosa 30,3° a 118,4° · Deserto 118,4° a 198,4° · Planície 198,4° a 281,8° · Pântano 281,8° a 335,4° · Floresta 335,4° a 30,3°.
- **O Olho**: centro (2048, 2048), cratera de 324 m de raio, borda até 614 m.
- Borda do mapa: névoa densa + serras altas. Nada pode deixar ver o fim do mundo.

## Texturas (camadas do Terrain)

Pinte por regras, misturando os pesos (nunca blocos duros):
- **Bioma** pelo ângulo, com transição de ~150 m
- **Inclinação**: acima de ~35° vira rocha em qualquer bioma
- **Altura**: topos das serras com rocha clara ou gelo
- **Mapas da erosão** (`Assets/Terrains/Kepra7/Mapas/`): fluxo = leitos secos e vales, erosão = rocha exposta, depósito = solo fino

Camadas por bioma: Planície (grama alienígena, terra) · Floresta (musgo, folhas, terra escura) · Pântano (lama, água rasa, musgo) · Deserto (areia, areia batida, rocha avermelhada) · Planície montanhosa (rocha, cascalho, gelo) · Borda do Olho (rocha escura com veios de cristal).

## Vegetação

- Use árvores e detalhes do Terrain, com densidade por bioma: floresta densa, pântano média, planície baixa, deserto rara (cactos e arbustos alienígenas), montanhosa só nas partes baixas.
- **Todo bioma precisa de vegetação** (madeira e folhas do primeiro gerador), inclusive o deserto.
- Nada de vegetação nos **pousos** (raio 150 m) nem em inclinação acima de 30°.
- Desempenho: a meta é rodar bem numa placa de **8 GB**. Limite instâncias por tile e use distância de desenho.

## Recursos e pontos de interesse (X, Z em metros)

Cada ponto é um **grupo** de veios num raio de ~80 m, assentado no terreno. Ferro, cobre e vegetação existem em **todo bioma**, com um grupo a menos de 300 m de cada pouso.

| Tipo | Posições |
| --- | --- |
| Pousos | Deserto (1280, 2987) · Montanhosa (2901, 2987) · Floresta (2901, 1792) · Pântano (2731, 427) · Planície (1024, 1109) |
| Carvão | (3755, 2731) · (3157, 2458) · (1792, 256) · (939, 1877) |
| Petróleo | (341, 3328) · (2901, 1067) · (3243, 171) |
| Urânio (em caverna) | (1451, 3584) · (3584, 3413) · (427, 1877) |
| Plutônio (caverna funda na borda do Olho) | (2432, 2304) · (1749, 1749) |
| Cristais alienígenas | (2219, 3285) · (3072, 3413) · (2048, 2603) · (2517, 1749) |
| Ruínas das expedições | E1 (3883, 171) · E2 (256, 3840) · E3 (3883, 3925) · E4 (3755, 1707) · E5 (512, 256) · E6 (1579, 2347) |

- O Terrain não faz cavernas por dentro: marque a entrada com um objeto vazio `CavernaEntrada` e deixe a caverna para um modelo do Blender.
- As ruínas usam objetos vazios `Ruina_E1` a `Ruina_E6` até os modelos ficarem prontos.

## Regras de composição (o que deixa bonito)

- **Pontos de referência**: cada bioma tem um marco visível de longe (uma árvore gigante, um arco de pedra, uma mesa no deserto, um pico nevado, um esqueleto de criatura no pântano).
- **O Olho no horizonte**: de cada pouso, a borda do Olho deve aparecer ao longe, puxando o jogador para o centro.
- **Caminhos naturais**: de cada pouso, um vale ou rampa leva aos primeiros recursos.
- **Transições**: entre biomas, uma faixa onde as duas vegetações se misturam.
- **Variedade**: evite áreas grandes e iguais; quebre com rochas, depressões e clareiras.
- **História no cenário**: as ruínas ficam mais conservadas e mais perto do Olho conforme o número da expedição cresce.

## Etapas

**Etapa 1: texturas.** Crie as camadas e pinte por regras. Prints de cima e de cada bioma.

**Etapa 2: vegetação.** Espalhe e mostre o total de instâncias por tile.

**Etapa 3: recursos, cavernas e ruínas.** Posicione pela tabela e confira se ficaram no chão e no bioma certo.

**Etapa 4: atmosfera.** Névoa da borda, céu lilás, luz do dia e da noite.

**Etapa 5: revisão visual com o Rafael.** Tire prints de cada pouso, de cada ruína e de longe do Olho. Para cada print, diga o que está bom e o que pode melhorar, segundo as regras de composição. Ajuste só o que o Rafael aprovar.
