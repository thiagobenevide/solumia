import 'package:agent_core/agent_core.dart';
import 'package:flutter/material.dart';

import '../api_esteira.dart';
import '../models.dart' show Json;
import '../screens/util.dart';
import '../ui/layer_funnel.dart';
import '../ui/solumia.dart';
import 'scene3d_live.dart';

/// What each Blender stage does, in plain words: the page is also the didactic material of the pipeline.
const stageLessons = <String, String>{
  'brief':
      'O pedido em texto ("o que a animação precisa mostrar") e, com --pack, os fatos do pacote de pesquisa. '
      'Cada batida factual do vídeo cita um fato por número: nada é afirmado sem fonte.',
  'storyboard':
      'Planejamento em dois níveis: a LLM local escreve primeiro o storyboard — o elenco de objetos (que fica '
      'o vídeo inteiro, então o mesmo astronauta aparece em todos os planos), o mundo (luz, chão, terreno) e '
      'a lista de planos com a batida e a duração de cada um.',
  'shots':
      'Depois, plano a plano: linguagem de câmera em vez de coordenadas — enquadramento (aberto, médio, '
      'fechado, detalhe), ângulo e movimento (push-in, pull-out, órbita). O runner calcula a câmera pelo '
      'tamanho do sujeito.',
  'timeline':
      'As ações são verbos em trilhas (andar, flutuar, girar, entregar…) relativos ao plano; o Python monta a '
      'linha do tempo global e corta o que transborda. Com narração, cada ação pode começar na palavra dita.',
  'assets':
      'Os objetos viram arquivos reais: prefabs (astronauta com rig, Terra, Lua, estação), modelos e texturas '
      'Poly Haven/NASA/Smithsonian achados pela descrição, pessoas MPFB. Licenças CC BY vão para os créditos.',
  'check':
      'Laço do crítico: o Blender renderiza um quadro por plano e o modelo de visão confere se o que a batida '
      'pede aparece. Só os planos reprovados são planejados de novo (até 3 rodadas).',
  'render':
      'Render final em Cycles na GPU (a LLM libera a VRAM antes), Full HD, com profundidade de campo por '
      'enquadramento e luz de três pontos.',
  'sound':
      'Foley sintetizado dos contatos da animação (passos; na Lua, som conduzido pelo traje) e credits.txt '
      'com as atribuições dos assets usados.',
};

const stageIcons = <String, IconData>{
  'brief': Icons.article_outlined,
  'storyboard': Icons.view_carousel_outlined,
  'shots': Icons.videocam_outlined,
  'timeline': Icons.timeline,
  'assets': Icons.texture,
  'check': Icons.visibility_outlined,
  'render': Icons.movie_filter_outlined,
  'sound': Icons.graphic_eq,
};

/// **Animação 3D** page: Blender animations (`./dark scene3d`), live while they are built.
class Scene3dTab extends StatefulWidget {
  const Scene3dTab({super.key, required this.api});

  final ApiEsteira api;

  @override
  State<Scene3dTab> createState() => _Scene3dTabState();
}

class _Scene3dTabState extends State<Scene3dTab> {
  String? _slug;

  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.all(24),
    children: [
      Text('Animação 3D', style: SText.headline),
      const SizedBox(height: 4),
      Text('Blender • roteiro de planos → cada plano → tempos → crítica visual → render', style: SText.bodySm),
      const SizedBox(height: 16),
      Sondagem<List<dynamic>>(
        intervalo: const Duration(milliseconds: 700),
        carregar: () => widget.api.liveBuild('scene3d'),
        construir: (context, items, _) {
          final lives = liveBuildsOf(items);
          if (lives.isEmpty) return const SizedBox.shrink();
          return Column(
            children: [
              for (final live in lives)
                Padding(
                  padding: const EdgeInsets.only(bottom: 16),
                  child: Scene3dLiveStage(live: live),
                ),
            ],
          );
        },
      ),
      Sondagem<List<dynamic>>(
        intervalo: const Duration(seconds: 5),
        carregar: widget.api.scenes3d,
        construir: (context, items, _) => _overview(items),
      ),
    ],
  );

  Widget _overview(List<dynamic> items) {
    if (items.isEmpty) {
      return const Empty(
        'Nenhuma animação ainda. Gere com ./dark scene3d "o que mostrar" --render.',
        icone: Icons.view_in_ar_outlined,
      );
    }
    var shots = 0, checks = 0, rendered = 0;
    for (final item in items) {
      final scene = item as Json;
      shots += (scene['shots'] as num? ?? 0).toInt();
      checks += (scene['checks'] as num? ?? 0).toInt();
      if (scene['video'] == true) rendered++;
    }
    final selected = _slug ?? (items.first as Json)['slug'] as String;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Expanded(
              child: MetricCard(label: 'Animações', value: '${items.length}'),
            ),
            const SizedBox(width: 16),
            Expanded(
              child: MetricCard(label: 'Planos', value: '$shots'),
            ),
            const SizedBox(width: 16),
            Expanded(
              child: MetricCard(label: 'Quadros conferidos', value: '$checks', detail: 'crítico visual'),
            ),
            const SizedBox(width: 16),
            Expanded(
              child: MetricCard(label: 'Renderizadas', value: '$rendered', detail: 'Cycles', color: SColors.success),
            ),
          ],
        ),
        const SizedBox(height: 24),
        LayoutBuilder(
          builder: (context, box) {
            final list = _SceneList(items: items, selected: selected, onSelect: (s) => setState(() => _slug = s));
            final detail = _SceneDetail(key: ValueKey(selected), api: widget.api, slug: selected);
            if (box.maxWidth < 1000) return Column(children: [list, const SizedBox(height: 16), detail]);
            return Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                SizedBox(width: 300, child: list),
                const SizedBox(width: 24),
                Expanded(child: detail),
              ],
            );
          },
        ),
      ],
    );
  }
}

class _SceneList extends StatelessWidget {
  const _SceneList({required this.items, required this.selected, required this.onSelect});

  final List<dynamic> items;
  final String selected;
  final ValueChanged<String> onSelect;

  @override
  Widget build(BuildContext context) {
    final cards = <Widget>[];
    for (final item in items) {
      final scene = item as Json;
      final slug = scene['slug'] as String;
      final stages = scene['stages'] as List? ?? const [];
      var done = 0;
      for (final s in stages) {
        if ((s as Json)['status'] == 'ok') done++;
      }
      cards.add(
        Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: InkWell(
            borderRadius: sCardRadius,
            onTap: () => onSelect(slug),
            child: SCard(
              selected: slug == selected,
              padding: const EdgeInsets.all(12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('${scene['title']}', maxLines: 2, overflow: TextOverflow.ellipsis, style: SText.titleMd),
                  const SizedBox(height: 4),
                  Text(
                    '${duration((scene['duration'] as num?)?.toDouble())} • ${scene['shots']} planos • ${scene['objects']} objetos',
                    style: SText.monoSm,
                  ),
                  const SizedBox(height: 8),
                  Row(
                    children: [
                      for (final s in stages)
                        Expanded(
                          child: Container(
                            height: 4,
                            margin: const EdgeInsets.only(right: 2),
                            decoration: BoxDecoration(
                              color: (s as Json)['status'] == 'ok' ? SColors.success : SColors.border,
                              borderRadius: BorderRadius.circular(2),
                            ),
                          ),
                        ),
                    ],
                  ),
                  const SizedBox(height: 4),
                  Text('$done de ${stages.length} etapas', style: SText.bodySm),
                ],
              ),
            ),
          ),
        ),
      );
    }
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [const SectionLabel('Animações'), ...cards]);
  }
}

/// One animation: the Blender funnel on top (click a stage to learn it and see what it produced).
class _SceneDetail extends StatefulWidget {
  const _SceneDetail({super.key, required this.api, required this.slug});

  final ApiEsteira api;
  final String slug;

  @override
  State<_SceneDetail> createState() => _SceneDetailState();
}

class _SceneDetailState extends State<_SceneDetail> {
  String? _stage;

  @override
  Widget build(BuildContext context) => Sondagem<Json>(
    intervalo: const Duration(seconds: 5),
    carregar: () => widget.api.scene3d(widget.slug),
    construir: (context, scene, _) {
      final stages = scene['stages'] as List? ?? const [];
      final current = _stage ?? _firstOpen(stages);
      final layers = <FunnelLayer>[];
      for (final item in stages) {
        final s = item as Json;
        final id = s['id'] as String;
        var state = layerStateOf(s['status'] as String? ?? '');
        if (id == current) state = LayerState.active;
        layers.add(
          FunnelLayer(
            title: s['nome'] as String? ?? id,
            detail: s['detalhe'] as String? ?? '',
            icon: id == current ? stageIcons[id] : null,
            state: state,
            onTap: () => setState(() => _stage = id),
          ),
        );
      }
      return Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('${scene['title']}', style: SText.headline),
          const SizedBox(height: 4),
          Text('${scene['slug']} • atualizado ${scene['updated']}', style: SText.monoSm),
          const SizedBox(height: 16),
          LayerFunnel(layers: layers, maxHeight: 96, minHeight: 56, minLayerWidth: 130),
          const SizedBox(height: 20),
          _StagePanel(api: widget.api, scene: scene, stage: current),
        ],
      );
    },
  );

  String _firstOpen(List stages) {
    for (final item in stages) {
      final s = item as Json;
      if (s['status'] != 'ok') return s['id'] as String;
    }
    return stages.isEmpty ? 'brief' : (stages.last as Json)['id'] as String;
  }
}

class _StagePanel extends StatelessWidget {
  const _StagePanel({required this.api, required this.scene, required this.stage});

  final ApiEsteira api;
  final Json scene;
  final String stage;

  @override
  Widget build(BuildContext context) => SCard(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Icon(stageIcons[stage] ?? Icons.circle_outlined, color: SColors.amber, size: 20),
            const SizedBox(width: 8),
            Text('Como funciona', style: SText.titleMd),
          ],
        ),
        const SizedBox(height: 8),
        Text(stageLessons[stage] ?? '', style: SText.bodySm.copyWith(color: SColors.text, height: 1.5)),
        const SizedBox(height: 16),
        _content(context),
      ],
    ),
  );

  Widget _content(BuildContext context) => switch (stage) {
    'brief' => _Brief(scene: scene),
    'storyboard' || 'assets' => _Cast(scene: scene),
    'shots' || 'timeline' => _Shots(scene: scene),
    'check' => _Checks(api: api, scene: scene),
    _ => _Render(api: api, scene: scene),
  };
}

class _Brief extends StatelessWidget {
  const _Brief({required this.scene});

  final Json scene;

  @override
  Widget build(BuildContext context) {
    final mustShow = scene['must_show'] as List? ?? const [];
    final claims = scene['claims'] as List? ?? const [];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const SectionLabel('Precisa aparecer'),
        Wrap(spacing: 6, runSpacing: 6, children: [for (final m in mustShow) Chip(label: Text('$m'))]),
        const SizedBox(height: 12),
        SectionLabel('Afirmações com fonte (${claims.length})'),
        for (final c in claims) Text('[${(c as Json)['fact']}] ${c['text']}', style: SText.bodySm),
      ],
    );
  }
}

class _Cast extends StatelessWidget {
  const _Cast({required this.scene});

  final Json scene;

  @override
  Widget build(BuildContext context) {
    final cast = scene['cast'] as List? ?? const [];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SectionLabel('Elenco (${cast.length}) • luz ${scene['lighting']} • chão ${scene['ground']}'),
        Wrap(
          spacing: 6,
          runSpacing: 6,
          children: [
            for (final c in cast)
              Chip(
                avatar: const Icon(Icons.view_in_ar_outlined, size: 16),
                label: Text('${(c as Json)['id']} • ${c['kind']}${'${c['text']}'.isEmpty ? '' : ' "${c['text']}"'}'),
              ),
          ],
        ),
      ],
    );
  }
}

class _Shots extends StatelessWidget {
  const _Shots({required this.scene});

  final Json scene;

  @override
  Widget build(BuildContext context) {
    final shots = scene['shot_list'] as List? ?? const [];
    final rows = <Widget>[];
    for (var i = 0; i < shots.length; i++) {
      final s = shots[i] as Json;
      final actions = s['actions'] as List? ?? const [];
      rows.add(
        Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              SizedBox(
                width: 120,
                child: Text(
                  'P${i + 1} • ${duration((s['start'] as num?)?.toDouble())}\n${(s['seconds'] as num?)?.toStringAsFixed(1)} s',
                  style: SText.monoSm,
                ),
              ),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('${s['beat']}', style: SText.labelLg),
                    const SizedBox(height: 4),
                    Wrap(
                      spacing: 6,
                      runSpacing: 4,
                      children: [
                        Chip(
                          visualDensity: VisualDensity.compact,
                          label: Text('${s['framing']} • ${s['angle']} • ${s['move']}'),
                        ),
                        for (final a in actions) Chip(visualDensity: VisualDensity.compact, label: Text('$a')),
                      ],
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      );
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [SectionLabel('Planos (${shots.length})'), ...rows],
    );
  }
}

class _Checks extends StatelessWidget {
  const _Checks({required this.api, required this.scene});

  final ApiEsteira api;
  final Json scene;

  @override
  Widget build(BuildContext context) {
    final files = scene['check_files'] as List? ?? const [];
    if (files.isEmpty) return Text('Sem quadros: rode com --render para o crítico conferir.', style: SText.bodySm);
    return Wrap(
      spacing: 8,
      runSpacing: 8,
      children: [
        for (final f in files)
          SizedBox(
            width: 240,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                ClipRRect(
                  borderRadius: sControlRadius,
                  child: AspectRatio(
                    aspectRatio: 16 / 9,
                    child: Image.network(api.scene3dFile(scene['slug'] as String, '$f'), fit: BoxFit.cover),
                  ),
                ),
                const SizedBox(height: 4),
                Text('$f', style: SText.monoSm),
              ],
            ),
          ),
      ],
    );
  }
}

class _Render extends StatelessWidget {
  const _Render({required this.api, required this.scene});

  final ApiEsteira api;
  final Json scene;

  @override
  Widget build(BuildContext context) {
    if (scene['video'] != true) return Text('Ainda não renderizada.', style: SText.bodySm);
    final slug = scene['slug'] as String;
    return Wrap(
      spacing: 8,
      children: [
        FilledButton.icon(
          onPressed: () => openUrl(context, api.scene3dFile(slug, 'scene.mp4')),
          icon: const Icon(Icons.play_arrow),
          label: const Text('Abrir scene.mp4'),
        ),
        OutlinedButton.icon(
          onPressed: () => openUrl(context, api.scene3dFile(slug, 'credits.txt')),
          icon: const Icon(Icons.copyright),
          label: const Text('Créditos'),
        ),
      ],
    );
  }
}
