# Esteira de vídeos dark

Roteiro do vault Obsidian + WAV → vídeo final (cortes, cenas, mídia, gráficos animados, FilmCraft, thumbs).
Entrada: `./dark <etapa> <projeto>` (`./dark -h` lista tudo); painel: `./dark panel`. Episódios em
`projetos/<canal>/<NNN>/` (id na CLI: `canal-NNN`); configuração: `config.toml` ← `perfis/<canal>.toml` ← `config.toml` do projeto.
Dados fora do repositório: `projetos/`, `acervo/` e `cache/` ficam em `$AGENT_DATA/empreendimento/` (padrão `~/agent-data`, ver `esteira/project.py`); todo caminho `projetos/...` ou `cache/...` abaixo é relativo a ela.
Para produzir um episódio, usar a skill `produzir-episodio`. Plano e decisões: `docs/PLANO.md`.
Craft Apps por N1 (`docs/PLANO-DATASET.md`): `esteira/n1/{filmcraft,photocraft,effectcraft}.py` = esquema (Pydantic → JSON
Schema/gramática) + executor/compilador N1 → comandos; `assemble` e a thumb geram N1 e executam; peça EC com
`peca.n1.json` é compilada (`ec.body`; guia `pecas/GUIA_N1_EC.md`); fotos pela receita `[foto]` (`esteira/photos.py`).
Dataset em `$AGENT_DATA/.../dataset/` (`esteira/dataset/`: `registro` JSONL que só cresce, `indice` SQLite, `exportar`,
`edicoes` (edição à mão → N1), `traduzir`, `inferir`, `treino_app` (LoRA por app, ≤12B, promoção pela bancada
`n1_*`)); CLI `./dark dataset [status|export|translate|edits|train|promote]`. Os testes usam dataset temporário (`tests/conftest.py`).
Formatos: `[video] formato = "16:9" | "9:16"` (Shorts do vault em `<canal>/Shorts/`, id `canal-NNNx`;
sobrescritas em `[vertical.*]` do `config.toml`). Citações vêm dos blocos `> [!cite]` do roteiro (PDF, página,
trecho EN, tradução PT; gerados por `.claude/scripts/artigo` no vault); sem bloco, o código tenta achar.
Modos (`[producao] modo` ou `modo:` no roteiro): `dark` (narração + bancos) ou `apresentador` (vídeo da
câmera na V1 cortado igual à narração, WAV sincronizado por correlação, B-roll dos bancos na V2 em ~45% do
tempo; `esteira/production.py`). Mídia: `esteira/library.py` guarda todo download com metadados (SQLite/FTS5
em `acervo/`) e é consultado antes das APIs; notas do modelo de visão ficam no acervo e não são refeitas.
Ver com `./dark library [search termos]`, nunca abrindo `acervo.db`.
Editor do painel (`esteira/editor.py`): gráficos (dados, tempo, efeitos de entrada/saída, caixas de texto livres
com *destaque*, presets das citações do roteiro) e thumbs (texto, layout, fundo enviado, caixas, vagas A/B), com
prévia ao vivo e assistente de IA (`[editor] motor_ia`). Gráfico salvo vira `manual: true` (o replanejamento o mantém).
Monitor do painel (`/monitor`, `esteira/monitor.py` + `esteira/graph.py`): GPU/CPU/energia e grafo da operação; o
rastro vem de `esteira/core/trace.py` (`cache/live/<pid>.json` e `cache/trace.jsonl`), gravado por
`local.ask` (stream), `claude.query`, `events.stage` e `roteirista`. Não ler esses arquivos inteiros.
Vagas (`esteira/core/locks.py`, vagas `machine` e `claude`): só um `./dark` pesado por vez na máquina; `--engine claude` em `curate`/`script`
usa a vaga "claude" e roda em paralelo. A fila do painel tem as duas pistas. Cada processo pesado fica em
`cache/processes.jsonl` (`esteira/core/processes.py`); monitor individual em `/processos/<id>` (`esteira/process_monitor.py`).
Opções de IA (painel → Opções, `esteira/core/options.py`, `cache/options.json`): motor padrão local/Claude, modelo
e tetos do Claude, motor e modelo local por operação (`local.ask` resolve pela etapa/prompt) e download
de modelos GGUF do Hugging Face (`llama.download`). `--engine` explícito vale para tudo. `./dark all <ep> --redo` (botão "Refazer tudo
do zero") retranscreve, refaz cortes e curadoria; com estilo do canal no Estúdio, troca
graficos+montar pelo corte pelo som + `estudio.produzir` (acervo de peças, sem os portões; para se o corte cortar palavra). Cortes: `transcrever._refinar` retranscreve regiões com palavras
esticadas (retakes que o Whisper engoliu); `cortes.repeticoes` corta retakes que sobraram na narração editada.
Bordas dos cortes caem no silêncio real (`cortes.envelope` com limiar local + `_borda_ini/_borda_fim`, pausa conforme a pontuação)
e passam pela regra de ouro de `esteira/edges.py` (nunca dentro do núcleo de palavra mantida; tempos do alinhamento forçado
`esteira/alignment.py` no `.venv-img`, `[cortes] alinhamento`; palavra cortada trava o portão do corte);
números partidos pelo Whisper ("12" ",5" "%") são juntados no alinhamento (`cortes._tokens`, `cenas.alinhar`).
Gráficos de número/lista entram quando o número é DITO (`plano._instante_numero`, `ancora`); números seguidos fazem
fila (o anterior encurta). Citação: duração pelo tempo de leitura EN+PT, autor em destaque, selo "link na
descrição"; `descricao.txt` (montar) traz as fontes com DOI. Testes das regras: `tests/test_sync.py`.
Gaguejos de 1–3 palavras dentro da tomada saem (`cortes._gaguejos`); o comparador de pares do LLM nunca tira uma
tomada do roteiro; o fim de `cortes.txt` traz a conferência da narração editada (frases faltando/incompletas).
Claquete falada (`esteira/clapper.py`): na gravação, "Corte parte N" confirma a leitura da parte N (parágrafo do
roteiro; `./dark parts <ep>` → `partes.txt` numerado), "Cancela parte N" descarta, sem marcador não usa; vale o
último corte. Com marcadores, `cortes.aplicar` usa esse caminho; sem eles, o antigo. Narração nova (`narracao.*`
que não é a editada, ver `narracao.render.json`) manda a bruta anterior para `gravacoes_anteriores/<data>/`.
O limpar puxa sozinho o WAV mais novo do episódio em `~/Music/Youtube/<Canal>/` (`gravacoes.atualizar`, origem em
`origem_audio.json`; não no modo apresentador).
Busca de mídia: a curadoria dá `chave_en` (o que TEM de aparecer) + `alternativas`; `midia.ordenar` põe os
candidatos de todos os bancos e do acervo por relevância (chave nas tags/descrição) e vídeo sem nada relevante cai
para foto. Pixabay: `PIXABAY_API_KEY_IMAGE`/`_VIDEO`, cache de 24 h em `cache/pixabay/`, termo em inglês com lang en.
Dinamismo: todo número com unidade dito vira gráfico (`plano._numeros_da_frase`, fora do teto de cobertura);
`graphics/keywords.py` escolhe 1–2 palavras-chave por frase (LLM, prompt `keywords`) → `chaves.json` → texto com
"pop" na V3 no instante dito, fora dos gráficos; o montar dá "socos" de zoom (`_ken_burns(socos)`) nesses instantes.
Direção por bloco (padrão; `studio/direction.py`, embeddings em `ai/embeddings.py` na porta 8082): blocos do roteiro →
momentos → leitura → 5 candidatas do acervo → escolha → preenchimento validado; tarefa `bloco_peca` na bancada.
Estúdio (`esteira/studio/`, plano em `docs/PLANO-ESTUDIO.md`): vídeo + estilo → corte pelo som da narração editada
(`studio/cut.py`, `./dark studio-cut`; emendas com reversão; tempos remapeados por `corte.palavras/frases/novo`) → portão do corte → apontamento (`studio/marking.py`: cena por trecho marcada pela pessoa; confirmar libera) → `diretor` (frase/trecho →
cena do cardápio, IA local; erro volta ao modelo, 2ª falha vai ao Claude em lote) → `compilar` (HyperFrames: `kit/`
estudio.js/css + mapa + mídia curada do plano) → render na GPU → loudnorm −14 LUFS → `verificar` (folha + visão local).
Gatilhos (`studio/triggers.py`, dado do estilo): padrão da fala → layout + peça + cor, prioridade menor vence; o diretor
fixa a peça do gatilho (a IA local só preenche) e `testar` decupa um roteiro sem IA (`POST /estudio/estilos/<id>/testar`).
Estilo também guarda `movimento`, `layouts`, `presenca`, `regras_cor`, `pecas` (ajuste por peça), lidos pelo kit;
`regras.filtro` = o que o canal NÃO usa (cardápio = `regras.cardapio()`); na produção vale o `modo:` do episódio e o
perfil de ritmo (`studio/rhythm.py`: `ritmo:` do roteiro ou curto para Short, longo para o resto).
Acervo de peças (`docs/PLANO-ACERVO.md`): `estudio/pecas/<id>/` (peca.js + peca.css + ficha.json), contrato em
`estudio/pecas/GUIA.md`, esquema e portão de entrada em `studio/piece.py` (`/api/v1/estudio/pecas`). Fábrica
(`studio/factory.py`, `./dark studio-factory fabrica:<pedido>`, vaga "claude"; dados em `$AGENT_DATA/.../estudio/fabrica/`):
o Claude gera peça + ficha, portão + visão local, revisão no app (aba Estúdio → Fábrica de peças). As cenas do
cardápio (`bancada.CENAS`) são peças `origem: kit` em `estudio/pecas/`; o `kit/` tem só o núcleo comum. Motor
EffectCraft das peças: `peca.jsx` + `pecas/_ec/` + `studio/ec.py` (`GUIA_EC.md`); na produção vira WebM com alfa na
camada `#ec`; comparação e decisão de motor por intenção em `fabrica.comparacao`/`aplicar_motores`. Ampliação
contínua do acervo pelas lacunas: `fabrica.ampliar` (relógio de 15 min em `web/queue.py`; ligada no app). Render só
do bloco: `./dark studio-block <ep> --block N` (`compilar.render_trecho` + `emendar`); troca de peça na linha do
tempo: `POST /producoes/<ep>/cenas/<id>/trocar`.
Modo apresentador (`studio/camera.py`, estilo com `modo: apresentador`): câmera cortada igual ao áudio, rosto (OpenCV) e
layouts FULL/SPLIT/B-roll/tela por trecho, na camada `#cam` do kit. Estilo = template: fontes por papel (`studio/fonts.py`, catálogo OFL + enviadas), legenda e intensidade
baixa/média/alta de som, motion e efeitos (`estilo.NIVEIS`; `--intensity` por produção). Estilos são dados (`studio/style.py`, `$AGENT_DATA/.../estudio/estilos/*.json`, semente `estudio/estilos/`;
cada salvamento é versão guardada em `estilos/versoes/<id>/vN.json`, ref `id@N`; exemplo de 30 s por versão em
`studio/sample.py`, `./dark studio-sample id@N`; template do episódio em `<ep>/estudio/template.json`, escolhido
na aba Roteiros; `previa.mp4` 540p ao lado de cada `final.mp4` para o player do app); Fluxo A
(`identidade.py`) = Claude propõe só dados pelas referências (pele, `regras.visual`, guia, exemplos); por vídeo, zero Claude (socorro do diretor só com `options.claude_fallback`). CLI: `./dark studio <ep>`, `studio-install`,
`estudio-estilo <id>`; API em `web/api_studio.py` (`/api/v1/estudio`); app: `lib/src/estudio/`. Motor (Node,
HyperFrames, Chromium) em `studio/engine.py`. Bancada de LLM: `esteira/bench.py` (`./dark bench [generate|run]`,
gabarito em `$AGENT_DATA/.../bancada/`).
Edição manual: `./dark open <ep>` → FilmCraft; `./dark export <ep>` reexporta; `assemble` guarda o
`.fcproj` editado à mão como `projeto.manual-*.fcproj` antes de gerar outro.

Pesquisa → produção com LLM local (plano e artigos em `docs/research/ROADMAP.md` na raiz; relatórios em `cache/<módulo>/`):
`factcheck.py` (`./dark factcheck <canal:N> [--annotate]`: afirmações atômicas × trechos de ~400 tokens dos PDFs
citados, juiz fatorado, evidência conferida palavra por palavra; o `script` roda e anota no fim), `research.py`
(`./dark research`: perguntas STORM → OpenAlex aberto → trechos por embeddings → achados com frase do PDF; o
`script` usa o pacote e cai no modo antigo com < 2 fatos), `policy.py` (`./dark policy <ep|canal:N>`: diretrizes
do YouTube em texto e imagem), `audience.py` (`./dark audience "sementes"`: sugestões de busca + comentários via
`yt-dlp` do venv → facetas → grupos → oportunidade), `ideas.py` (`./dark ideas <mapa> --channel`: gera, deduplica,
rubrica e torneio por pares), `corrections.py` (`./dark fix <ep> "pedido"` → `adjust`; log em
`cache/corrections.jsonl`), `moments.py` (`./dark library moments`: janelas de 3 s descritas; `media` escolhe o
trecho), 3D: `scene3d.py` (`./dark scene3d "..." --seconds 60 --pack <slug> --render`: roteiro de planos → cada
plano → tempos oficiais → crítica por plano), `scene3d_runner.py` (roda dentro do Blender: câmera por plano,
legendas presas à câmera), `scene3d_prefabs.py` (astronauta articulado, Terra, Lua, estação), `scene3d_actions.py`
+ `scene3d_motion.py` (ações → quadros-chave; a matemática é testável), `scene3d_assets.py` (Poly Haven CC0:
`./dark scene3d-assets sync|search`, arquivos em `DATA/assets3d/`; o catálogo de modelos inclui os 219 da NASA, slug
`nasa:`), `scene3d_packs.py` (pacotes solar_system/moon/earth_nature/spacecraft: instalados sob demanda pela cena ou
`./dark scene3d-assets packs install <pacote|nicho|all>`, nichos technology/finance/astronomy/history; créditos CC BY
em `credits.txt` ao lado do vídeo), `scene3d_sources.py` (fontes abertas: Smithsonian 3D CC0 no catálogo de modelos
como `si:`, Sketchfab CC BY/CC0 quando nada da biblioteca serve e há `SKETCHFAB_TOKEN`, ícones Iconify só de licença
aberta, fotos ESA/Hubble/Webb CC BY no céu com `stars` + `environment`, países do Natural Earth),
`scene3d_graphics.py` (kinds `icon` = SVG extrudado em pé; `map` = países em relevo, os de `text` em destaque),
`blend_study.py` + `blend_inspect.py` (`./dark blend-study <pasta>`: .blend de referência → relatório só de estrutura por
arquivo, um Blender por arquivo com `--disable-autoexec`, do menor ao maior, pula o que não cabe na RAM livre; resumo
sem nomes em `DATA/blend_study/knowledge.md` para a LLM local), e o que ele ensinou já está no runner: profundidade de campo por enquadramento
(`F_STOP`, foco no sujeito; f/8 em foto de produto), três pontos com luz de área fora do espaço e da Lua (potência =
irradiância do sol × π d²), Corrective Smooth + Weighted Normal nas pessoas e `preflight` antes do render (liga no render
o modificador só do viewport; avisa textura faltando, escala negativa/não aplicada, malha pesada, sem câmera),
`scene3d_sound.py` (Foley sintetizado dos contatos da animação: passos; na Lua, som conduzido pelo traje),
`scene3d_electronics.py` (wafer, die, chip cpu/gpu/ram, transistor FinFET; cena de eletrônica = foto de produto:
softboxes só nos reflexos + sonda de reflexo), `scene3d_people.py` (pessoas MPFB/MakeHuman CC0 por descrição, cache
`DATA/assets3d/people/<slug>.blend`; MPFB instalado no Blender do usuário, por isso sem `--factory-startup`),
`scene3d_finance.py` (casa com texturas Poly Haven e tela de cotações com velas; carro = modelo Khronos CC BY). O chão
na Terra segue o ambiente (`ground_surface`: asfalto na cidade, piso em interior, grama em parque).
Interiores: `scene3d_rooms.py` (salas office/dealership/living_room/bank: acabamentos + móveis Poly Haven, sem bpy) e
`scene3d_interiors.py` (set com paredes de backface culling, janelas, luz de teto; câmera presa dentro da sala por
`stay_inside`). Objetos de mão (phone, car_key, card, cash, document ou qualquer model pequeno): `parent` = personagem e
`hold` = left/right/either (either = mão livre, direita primeiro); `scene3d_hands.py`: objeto fino (< 5 mm: cartão,
notas, papel) em pinça nos dedos; o resto em pega de força (lado mais fino deitado na palma, o mais longo atravessado,
borda além dos nós para os dedos envolverem), assenta o objeto contra a pele da palma e fecha cada falange até o contato com a malha do objeto (auto-grasp do GraspIt!, por cinemática direta
no repouso da mão; sem malha ou sem dedos, curvatura fixa) e faz a ação `hand_over` (target = objeto segurado, `to` = quem recebe, `hand` opcional = mão que recebe, senão a livre:
viram-se, estendem o braço, troca de mão no meio por Child Of com influência constante).
As ações do elenco são gravadas antes das câmeras: cada plano enquadra o sujeito onde ele está no início do plano. Comandos falados (`voice_commands.py`): "IA, monta…"
na gravação é achado no limpar (como a claquete), sai do corte e vai para `<ep>/commands.json`; `./dark commands <ep>
[--render]` interpreta (LLM local: scene3d, hand_overlay, broll, graphic), acha o instante na narração editada e gera o 3D.
Logo na mão (`hand_overlay.py`): MediaPipe Hands + filtro 1€ + Simple Icons; `studio/camera.cut_camera` devolve
`camera.hands.mp4` quando há pedido. B-roll por voz: `commands --render` busca a mídia (`prepare_media`) e o
`compiler._media` a põe por cima do plano na janela do comando (no apresentador, B-roll obrigatório); gráfico por voz:
`direction.direct` lê o momento com as palavras do pedido (`steer_moments`) e sempre põe peça (decisão "voz"). Realismo 3D: astronauta = traje EMU da NASA com rig (`scene3d_rig.py`, `./dark
scene3d-assets rig` → `assets3d/nasa/astronaut_rig.blend`; sem ele, o boneco de primitivas), Terra/Lua com mapas
reais em `assets3d/planets/`, chão (`ground: moon|earth`) com relevo, rochas e sol duro na Lua; ação `walk` (Froude). Blender 4.5 em `~/development/blender` ou `BLENDER`.
Migração para inglês em andamento (`docs/GLOSSARIO-INGLES.md` na raiz): `esteira/core/`, `esteira/ai/` e a CLI já migrados; dados gravados
antes dela são reescritos por `python -m esteira.migrate_english` (com o painel e os `./dark` parados).

## Divisão do trabalho

- Código (Python) primeiro; LLM local (`esteira/ai/local.py`, llama.cpp `gemma-4-12b` para texto e visão; o diretor do Estúdio usa `qwen3.8-27b` pelas Opções) para
  decisões operacionais; Claude (`esteira/ai/claude.py`, `claude -p` com teto em `[claude]`) só como
  escalonamento automático. Prompts em `esteira/ai/prompts/*.md`; respostas em cache (`cache/`).
- Toda etapa grava eventos em `<ep>/log/events.jsonl` (`esteira/core/events.py`): ler com
  `./dark status` / `./dark log`, nunca o arquivo inteiro.

## Economia de tokens (prioridade)

- Ler dados do episódio só pelas visões compactas: `./dark summary <ep> [--scenes 3,5] [--no-text]`,
  `./dark words <ep> --from S --to S`. Editar o plano só com `./dark adjust <ep>` (JSON Lines, um
  comando para várias cenas). Nunca Read/cat em `plano.json`, `transcricao.json`, `alinhamento.json`.
- Imagens: uma folha por vez (`revisao_NN.jpg`, `quadros.jpg`); após refazer, revisar só as cenas
  refeitas. Não extrair quadros soltos com ffmpeg.
- Código: `grep -n` e ler só o trecho necessário; não reler arquivo que acabou de ser editado.
- Respostas curtas: o que foi feito, o que falhou, próximo passo. Sem repetir saída de comandos.

## Notas técnicas

- FilmCraft via `filmcraft-cli mcp` (cliente `esteira/filmcraft.py`); IDs de clipes vêm das respostas,
  nunca fixos. 254016000000 ticks/s. `filmcraft-cli commands` lista os comandos.
- Sem `PEXELS_API_KEY`/`PIXABAY_API_KEY` no `.env` só há fotos do Openverse (200 buscas/dia).
- Transcrição: faster-whisper large-v3 na GPU (RTX 5060 Ti), libs CUDA via pip.
- Sem pip no sistema: `~/.local/bin/uv pip install --python .venv/bin/python ...` e registrar em
  `requirements.txt`.
- ffmpeg 6.1: dimensões ímpares com yuv420 abortam o processo (`malloc(): corrupted top size`).
- Gráficos: `esteira/graphics/effectcraft.jsx` monta cada peça como `.ecproj` (EffectCraft, camadas nomeadas) e
  `effectcraft-cli render` gera ProRes 4444 com alfa na V4; `.ecproj` salvo à mão é renderizado como está
  (`manual_ec`). `[graficos] motor = "html"` volta ao Chromium (`modelos/*.html`, também usados na prévia do editor).
- Thumbs: `esteira/photocraft.py` monta `.pcraft` em camadas ao lado do PNG (`[thumb] motor`); `.pcraft` salvo à mão
  refaz o PNG ao abrir a aba Thumbs. Fontes do projeto instaladas como TTF em `~/.local/share/fonts` (Inter Var,
  Playfair Display, JetBrains Mono): sem elas o EffectCraft/PhotoCraft trocam a fonte.
- Geração de imagem (thumbs): RealVisXL em `.venv-img` (PyTorch cu128), chamado por subprocesso.
- llama.cpp em modo roteador (`esteira/ai/llama.py`): um `llama-server` em :8081, compartilhado com o worker da
  plataforma, serve os GGUF de `~/agent-data/modelos` (visão = subpasta com `mmproj-*`); binário em
  `~/development/llama.cpp/build/bin`. `free_gpu()` antes do Whisper/SDXL (16 GB de VRAM).

## Compact instructions

Ao compactar, manter: episódio em andamento, etapa atual, cenas pendentes de revisão (ids) e decisões
de busca já tomadas. Descartar saídas de comandos e descrições de imagens já avaliadas.
