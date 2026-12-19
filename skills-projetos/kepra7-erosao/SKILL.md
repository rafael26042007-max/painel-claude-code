---
name: kepra7-erosao
version: "1.0"
description: Use quando for aplicar EROSÃO (hidráulica e térmica) ao relevo de Kepra-7 (Data Frontier) NA UNITY pelo unityMCP, sem quebrar emendas, pousos e O Olho, e gerar mapas de fluxo para a textura. Skill 2 de 3 do mapa: só depois da kepra7-relevo; antes da kepra7-composicao.
---

# Kepra-7: erosão do relevo (Unity)

Você vai deixar o relevo de **Kepra-7** com cara natural, simulando chuva e desmoronamento, no projeto Unity
**DataFrontier-Lab** pelo **unityMCP** (MCP for Unity, http://localhost:8080/mcp).

Ordem das skills do mapa: **kepra7-relevo → kepra7-erosao → kepra7-composicao**.
Esta skill só roda **depois** da kepra7-relevo aprovada.

## Antes de começar

- Tarefa grande: peça ao Dev para usar a conexão **Anthropic**.
- Unity aberta com o servidor do MCP ligado (**Ctrl+Shift+M → Start Server**).
- Confira se existe `Assets/Terrains/Kepra7/Backup/original.raw` (gerado pela kepra7-relevo). Sem ele, pare e avise.

## Como trabalhar com o Rafael

- Chame de Rafael ou Dev, em português.
- Trabalhe em **etapas**, pare ao fim de cada uma e espere "pode seguir".
- Antes de cada etapa, lembre ele de fazer **Check in** no Unity Version Control.
- Explique o porquê, comente o código e diga onde cada trecho entra. Em erro, tabela de erro antes da solução.
- Escreva **scripts do Editor** em C# (`Assets/Editor/Kepra7Mapa/`) e use o unityMCP para criar, compilar, rodar e ler o console. Nada de calcular pelo chat.

## Regras que a erosão não pode quebrar

- Trabalhe sempre no **array global de 4097 x 4097** (o `original.raw`), nunca tile por tile. Erosão por tile cria degraus nas emendas.
- Seed fixa **7**: o mapa é único e tem que sair igual toda vez.
- **Pousos** continuam planos (raio 150 m, inclinação < 5°): máscara de erosão 0 neles, com falloff suave. Coordenadas (X, Z): Deserto (1280, 2987), Planície montanhosa (2901, 2987), Floresta (2901, 1792), Pântano (2731, 427), Planície (1024, 1109).
- **O Olho** (centro 2048, 2048, raio 324 m) mantém a forma: a parede pode ganhar ravinas, mas o fundo e a borda (até 614 m) não podem sumir.
- **Serras da borda** continuam altas o bastante para esconder o fim do mapa.
- Guarde o resultado num novo `.raw` (`Backup/erodido.raw`), sem apagar o original.

## Técnica

**Erosão hidráulica (gotas):** cada gota nasce num ponto aleatório (seed fixa), desce pelo gradiente, pega sedimento onde corre rápido e deposita onde desacelera. Parâmetros iniciais:

| Parâmetro | Valor |
| --- | --- |
| Inércia | 0,05 |
| Fator de capacidade de sedimento | 4 |
| Capacidade mínima | 0,01 |
| Velocidade de erosão | 0,3 |
| Velocidade de depósito | 0,3 |
| Evaporação | 0,01 |
| Gravidade | 4 |
| Vida máxima da gota | 30 passos |
| Raio de erosão | 3 amostras |

- Quantidade: comece com ~70.000 gotas por km² e ajuste.
- Intensidade por bioma: montanhosa 1,0 · floresta 0,8 · deserto 0,4 · planície 0,5 · pântano 0,3.
- Desempenho: para o mapa inteiro, use **Burst + Jobs** ou um **compute shader**. Em C# simples, rode só o teste de 1 km.

**Erosão térmica (desmoronamento):** depois da hidráulica, onde a inclinação passar do **ângulo de talude (~38°)**, mova material para o vizinho mais baixo. Umas 50 iterações, taxa 0,5. Isso suaviza as encostas que a chuva deixou pontudas.

**Mapas para a próxima skill:** durante a simulação, grave em texturas (`Assets/Terrains/Kepra7/Mapas/`):
- **Fluxo**: por onde passou mais água (vira rios secos, vales e caminhos)
- **Erosão**: onde perdeu terra (vira rocha exposta)
- **Depósito**: onde acumulou terra (vira solo, lama, areia fina)

## Etapas

**Etapa 1: teste de 1 km.** Na cena `MapaTeste` (área X e Z de 1536 a 2560), rode a hidráulica e a térmica. Mostre antes e depois (prints, se o unityMCP conseguir) e os mapas de fluxo.

**Etapa 2: ajuste.** Com o Rafael, ajuste os parâmetros até ele gostar: mais ou menos ravinas, encostas mais suaves ou mais duras.

**Etapa 3: mapa completo.** Rode no array global, divida em tiles de novo e reaplique **SetNeighbors**.

**Etapa 4: conferência.** Tabela com: emendas (diferença 0), inclinação dos pousos (< 5°), profundidade e raio do Olho, altura das serras da borda, picos ou buracos estranhos (valores fora do normal) e o tempo que a erosão levou.

Só depois da aprovação, passe para a skill **kepra7-composicao**.
