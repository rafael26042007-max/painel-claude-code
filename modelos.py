"""
modelos.py — skills prontas para instalar com um clique (pode editar antes de salvar).
Para adicionar outra, é só colocar mais um item na lista MODELOS.
"""

MODELOS = [
    {
        "titulo": "Blender (scripts bpy)",
        "categoria": "3D",
        "nome": "blender-bpy",
        "conteudo": """---
name: blender-bpy
description: Use quando o usuário pedir para modelar, montar cenas, criar peças ou exportar modelos 3D no Blender por meio de scripts Python (bpy).
---

# Modelagem 3D no Blender com Python (bpy)

## Objetivo
Gerar scripts `.py` que criam ou alteram modelos no Blender, rodando sem abrir a interface.

## Como rodar
- Sem interface: `blender --background --python script.py`
- Num arquivo existente: `blender arquivo.blend --background --python script.py`
- No Windows o executável costuma estar em `C:\\Program Files\\Blender Foundation\\Blender <versão>\\blender.exe`.

## Convenções
1. Comece limpando a cena só se o usuário pedir: `bpy.ops.wm.read_factory_settings(use_empty=True)`.
2. Use **escala real em metros**: `bpy.context.scene.unit_settings.system = 'METRIC'` e `scale_length = 1.0`.
   Medidas em mm viram `valor / 1000`.
3. Prefira criar malha com `bmesh` ou primitivas (`bpy.ops.mesh.primitive_cylinder_add(...)`) e
   **dê nome a cada objeto** (`obj.name = "bloco_motor"`).
4. Agrupe peças em coleções: `col = bpy.data.collections.new("Motor"); bpy.context.scene.collection.children.link(col)`.
5. Use modificadores em vez de editar vértices na mão: Bevel, Mirror, Array, Boolean, Subdivision Surface.
   Aplique só no final: `bpy.ops.object.modifier_apply(modifier="Bevel")`.
6. Materiais: crie com `use_nodes = True` e ajuste o Principled BSDF (Base Color, Metallic, Roughness).
7. Salve sempre: `bpy.ops.wm.save_as_mainfile(filepath="saida.blend")`.

## Exportar
- glTF: `bpy.ops.export_scene.gltf(filepath="modelo.glb")`
- STL (impressão 3D): `bpy.ops.wm.stl_export(filepath="peca.stl")` (Blender 4.x)
- FBX (Unity): `bpy.ops.export_scene.fbx(filepath="modelo.fbx", apply_scale_options='FBX_SCALE_ALL')`

## Erros comuns
- `bpy.ops` falha sem contexto em modo background: prefira `bpy.data` e `bmesh` quando der.
- Rotação em radianos: use `math.radians(90)`.
- Unity usa Y para cima e o Blender usa Z: exporte FBX com `axis_forward='-Z', axis_up='Y'`.
""",
    },
    {
        "titulo": "Three.js (cenas 3D na web)",
        "categoria": "3D",
        "nome": "threejs-cenas",
        "conteudo": """---
name: threejs-cenas
description: Use quando o usuário pedir uma cena, visualizador ou jogo 3D no navegador com Three.js, incluindo carregar modelos .glb/.gltf.
---

# Cenas 3D com Three.js

## Estrutura mínima
1. `Scene`, `PerspectiveCamera` (fov 50–75), `WebGLRenderer({ antialias: true })`.
2. Luzes: uma `HemisphereLight` + uma `DirectionalLight` com sombra.
3. `OrbitControls` para girar a câmera.
4. Loop com `renderer.setAnimationLoop(animar)`.
5. Trate o redimensionamento da janela (aspect da câmera + `setSize`).

## Importação
Use módulos ES pelo import map:
```html
<script type="importmap">
{ "imports": { "three": "https://cdn.jsdelivr.net/npm/three/build/three.module.js",
               "three/addons/": "https://cdn.jsdelivr.net/npm/three/examples/jsm/" } }
</script>
```

## Modelos
- `GLTFLoader` para `.glb`. Centralize com `Box3().setFromObject(modelo).getCenter(...)`.
- Para modelos vindos do Blender, exporte glTF com "+Y Up".

## Desempenho
- Reaproveite geometrias e materiais; use `InstancedMesh` para muitos objetos iguais.
- `renderer.setPixelRatio(Math.min(devicePixelRatio, 2))`.
- Libere memória com `geometry.dispose()` e `material.dispose()`.

## Erros comuns
- Tela preta: faltou luz ou a câmera está dentro do objeto.
- Cores lavadas: use `renderer.outputColorSpace = THREE.SRGBColorSpace`.
""",
    },
    {
        "titulo": "OpenSCAD (peças paramétricas)",
        "categoria": "3D",
        "nome": "openscad-pecas",
        "conteudo": """---
name: openscad-pecas
description: Use quando o usuário pedir peças mecânicas paramétricas, suportes, caixas ou qualquer modelo para impressão 3D em OpenSCAD.
---

# Peças paramétricas em OpenSCAD

## Regras
1. Todas as medidas em **milímetros**, declaradas como variáveis no topo do arquivo.
2. Um `module` por peça, com parâmetros e valores padrão.
3. Use `$fn = 64;` para círculos lisos (mais alto só na exportação final).
4. Furos: `difference()` com o cilindro do furo 0,2–0,4 mm maior (folga de impressão).
5. Comente cada bloco dizendo o que ele forma.

## Exportar sem abrir o programa
`openscad -o peca.stl peca.scad`
Mudando parâmetros: `openscad -D "largura=40" -o peca.stl peca.scad`

## Erros comuns
- Faces coincidentes em `difference()`: aumente o objeto que subtrai 0,01 mm para os lados.
- Paredes finas demais: mínimo de 2 × o diâmetro do bico (ex.: 0,8 mm para bico de 0,4).
""",
    },
    {
        "titulo": "Unity C# (scripts de jogo)",
        "categoria": "Jogos",
        "nome": "unity-csharp",
        "conteudo": """---
name: unity-csharp
description: Use quando o usuário pedir scripts C# para Unity — MonoBehaviours, ScriptableObjects, UI, física, salvamento ou ferramentas de editor.
---

# Scripts C# para Unity

## Convenções
1. Um `MonoBehaviour` por arquivo; o nome do arquivo é igual ao da classe.
2. Campos configuráveis: `[SerializeField] private` em vez de `public`.
3. Pegue referências em `Awake`, use-as em `Start`/`Update`. Nunca use `GetComponent` dentro do `Update`.
4. Física em `FixedUpdate`; entrada do jogador em `Update`.
5. Dados de configuração (itens, preços, níveis) em `ScriptableObject`.
6. Eventos com `System.Action` ou `UnityEvent` para desacoplar sistemas.

## Ao entregar
- Diga em qual GameObject o script vai e quais campos preencher no Inspector.
- Se criar menus de editor, coloque o arquivo numa pasta `Editor/`.

## Erros comuns
- `NullReferenceException`: campo do Inspector não preenchido — valide em `Awake` com mensagem clara.
- Comparar float com `==`: use `Mathf.Approximately`.
""",
    },
    {
        "titulo": "Revisão de código guiada",
        "categoria": "Estudo",
        "nome": "revisao-guiada",
        "conteudo": """---
name: revisao-guiada
description: Use quando o usuário pedir para revisar, corrigir ou entender um código e quiser aprender — dá pistas antes da solução.
---

# Revisão de código guiada

1. Leia o código inteiro antes de comentar.
2. Monte uma tabela de problemas: | Linha | Tipo (sintaxe/lógica/estilo) | Pista |
3. Para cada problema, dê primeiro uma **pista** ou pergunta que leve o usuário a achar o erro.
4. Só mostre a correção completa se o usuário pedir ou depois da tentativa dele.
5. Ao corrigir, comente cada mudança e diga a linha exata onde ela entra.
""",
    },
]
