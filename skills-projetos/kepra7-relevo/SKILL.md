---
name: kepra7-relevo
version: "1.0"
description: Use quando for GERAR ou refazer o RELEVO do mapa de Kepra-7 (Data Frontier) NA UNITY pelo unityMCP — terreno 4x4 km em 16 tiles, ruído natural por bioma, O Olho no centro, serras da borda e pousos planos. Skill 1 de 3 do mapa (depois: kepra7-erosao e kepra7-composicao). Não é para modelar peças no Blender (isso é a datafrontier-blender).
---

# Kepra-7: relevo do mapa (Unity)

Você vai gerar o relevo do mapa do jogo **Data Frontier: Kepra-7** no projeto Unity **DataFrontier-Lab**
(Unity 6.3 LTS, 6000.3.29f1, URP), usando o **unityMCP** (MCP for Unity, http://localhost:8080/mcp).

Ordem das skills do mapa: **kepra7-relevo → kepra7-erosao → kepra7-composicao**.

## Antes de começar

- Esta tarefa é grande: peça ao Dev para usar a conexão **Anthropic** (o gemma4:26b se perde aqui).
- A Unity precisa estar aberta com o servidor do MCP ligado: **Ctrl+Shift+M → Start Server** (bolinha verde "Session Active").
- Limite com outras skills: aqui é só o **terreno na Unity**. Modelos 3D (cavernas, ruínas, máquinas) ficam com a **datafrontier-blender**.

## Como trabalhar com o Rafael

- Chame de Rafael ou Dev, em português.
- Trabalhe em **etapas**. Ao fim de cada uma, pare, mostre o resultado e espere ele dizer "pode seguir".
- Antes de cada etapa, lembre ele de fazer **Check in** no Unity Version Control, para poder voltar se ficar ruim.
- Ele gosta de aprender: explique o porquê de cada parte, comente o código e diga a posição exata onde cada trecho entra. Se algo der errado, mostre uma tabela de erro (o que aconteceu, por quê, como resolver) antes da solução.
- Não faça a matemática por dezenas de chamadas do MCP. Escreva **scripts do Editor** em C# e use o unityMCP para criar o script, compilar, rodar o item de menu e ler o console.

## Fatos do mapa (não mude sem o Rafael pedir)

- Mapa único, feito à mão, igual para todos: **sempre a mesma seed (7)**. Nada aleatório a cada execução.
- Tamanho: **4096 x 4096 m**. Eixo X = leste, Z = norte, origem (0,0) no canto sudoeste.
- Divisão: **4 x 4 tiles de 1024 m**, heightmap de **1025** por tile (1 m por amostra). Altura máxima do terreno (size.y): **600 m**.
- Continente **sem borda visível**: nos últimos ~400 m de cada lado, **serras altas** (somadas à névoa, escondem o fim do mapa).
- **O Olho**: abismo no centro (2048, 2048). Cratera de raio **324 m**, fundo na altura 0. Borda elevada entre 324 m e **614 m** do centro.
- Biomas em fatias, pelo ângulo em volta do centro (0° = leste, sentido anti-horário):

| Bioma | Ângulo | Relevo |
| --- | --- | --- |
| Planície montanhosa (norte) | 30,3° a 118,4° | Alto, cristas (ridged noise), cavernas |
| Deserto (oeste) | 118,4° a 198,4° | Dunas alongadas e uma mesa de pedra |
| Planície (sudoeste) | 198,4° a 281,8° | Quase plano, ondulação suave |
| Pântano (sudeste) | 281,8° a 335,4° | O mais baixo e plano, com depressões rasas |
| Floresta (leste) | 335,4° a 30,3° | Colinas arredondadas |

- Transição entre biomas: **suave, ~150 m de largura**. Nunca uma linha reta visível.
- Pontos de pouso (precisam ficar **planos**, raio de 150 m, inclinação menor que 5°):

| Pouso | X | Z |
| --- | --- | --- |
| Deserto | 1280 | 2987 |
| Planície montanhosa | 2901 | 2987 |
| Floresta | 2901 | 1792 |
| Pântano | 2731 | 427 |
| Planície | 1024 | 1109 |

## Como gerar (técnica)

1. Gere **um único array global** de 4097 x 4097 floats (0 a 1) e só no fim divida em tiles. Assim as emendas entre tiles batem e não aparecem degraus.
2. Base de cada bioma: **fBm de Perlin** (6 oitavas, lacunarity 2, gain 0,5) com **domain warping** leve, para não parecer ruído repetido. Montanhas usam **ridged noise**. Dunas usam ruído esticado numa direção.
3. Cada bioma tem altura base própria (normalizada em 600 m): pântano ~0,30, planície ~0,33, deserto ~0,35, floresta ~0,36, planície montanhosa 0,45 a 0,75, serras da borda até 1,0.
4. Misture os biomas com **pesos suaves pelo ângulo** (smoothstep na largura de transição), nunca por if/else seco.
5. Aplique as máscaras por cima: serras da borda (distância até a beirada), O Olho (cratera íngreme até 0 no centro, borda um pouco mais alta) e os pousos (achatar com falloff suave).
6. Divida em tiles, crie TerrainData (heightmapResolution 1025, size 1024 x 600 x 1024), posicione os Terrains e chame **SetNeighbors** em todos.
7. Salve os TerrainData como assets em `Assets/Terrains/Kepra7/` e o script em `Assets/Editor/Kepra7Mapa/`, com um item de menu (ex.: **Kepra7 > Gerar Relevo**).
8. Exporte também o array global como `.raw` em `Assets/Terrains/Kepra7/Backup/original.raw`, para a skill de erosão poder voltar ao relevo original.

## Etapas

**Etapa 1: teste de 1 km.** Numa cena `MapaTeste`, gere só a área de 1024 x 1024 m em volta do Olho (X e Z de 1536 a 2560), usando as mesmas funções globais. Confira e mostre: o Olho no centro, a borda dele, o começo das fatias dos biomas e as transições suaves.

**Etapa 2: mapa completo.** Gere os 4 x 4 tiles na cena principal do mapa.

**Etapa 3: conferência.** Rode um relatório e mostre ao Rafael numa tabela:
- Altura mínima e máxima de cada tile
- Emendas: diferença de altura na borda entre tiles vizinhos (tem que ser 0)
- Inclinação média e máxima em cada pouso (tem que ser menor que 5°)
- O Olho: profundidade e raio medidos
- Se o unityMCP conseguir, prints de cima e de um pouso

Só depois da conferência aprovada, passe para a skill **kepra7-erosao**.
