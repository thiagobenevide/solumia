import 'package:flutter/material.dart';

import '../api_esteira.dart';
import '../youtube/youtube_api.dart';
import '../studio/studio_tab.dart';
import '../recording/recording_tab.dart';
import '../scene3d/scene3d_tab.dart';
import '../ui/layer_funnel.dart';
import '../ui/solumia.dart';
import '../youtube/youtube_tab.dart';
import 'library_tab.dart';
import 'costs_tab.dart';
import 'dataset_tab.dart';
import 'factory_tab.dart';
import 'queue_tab.dart';
import 'monitor_tab.dart';
import 'options_tab.dart';
import 'processes_tab.dart';
import 'production_tab.dart';
import 'scripts_tab.dart';

/// One module page: an esteira stage or a support page (tracking and configuration).
class _Page {
  const _Page(this.titulo, this.subtitulo, this.icone, this.construir);

  final String titulo;
  final String subtitulo;
  final IconData icone;
  final Widget Function(BusinessScreen t) construir;
}

/// Esteira stages, in the order the video goes through them.
final _stages = <_Page>[
  _Page('Canais', 'planejar', Icons.smart_display_outlined, (t) => YoutubeTab(api: t.youtube, esteira: t.api)),
  _Page('Estúdio', 'definir o estilo', Icons.auto_awesome_motion_outlined, (t) => StudioTab(api: t.api)),
  _Page('Fábrica', 'ideias, motion e thumbs', Icons.precision_manufacturing_outlined, (t) => FactoryTab(api: t.api)),
  _Page('Animação 3D', 'Blender', Icons.view_in_ar_outlined, (t) => Scene3dTab(api: t.api)),
  _Page('Roteiros', 'escrever e escolher', Icons.description_outlined, (t) => ScriptsTab(api: t.api)),
  _Page('Fila', 'produzir', Icons.queue_outlined, (t) => QueueTab(api: t.api)),
  _Page('Produção', 'revisar episódios', Icons.movie_outlined, (t) => ProductionTab(api: t.api)),
];

/// Support pages, outside the flow: tracking and configuration.
final _support = <(String, List<_Page>)>[
  (
    'Acompanhamento',
    [
      _Page('Monitor', 'máquina', Icons.memory, (t) => MonitorTab(api: t.api)),
      _Page('Processos', 'execuções', Icons.terminal, (t) => ProcessesTab(api: t.api)),
      _Page('Custos', 'gastos', Icons.payments_outlined, (t) => CostsTab(api: t.api)),
      _Page('Dataset', 'treino e backup', Icons.dataset_outlined, (t) => DatasetTab(api: t.api)),
    ],
  ),
  ('Captura', [_Page('Gravação', 'câmera e tela', Icons.videocam_outlined, (t) => const RecordingTab())]),
  (
    'Configuração',
    [
      _Page('Acervo', 'mídia baixada', Icons.perm_media_outlined, (t) => LibraryTab(api: t.api)),
      _Page('Opções', 'motores de IA', Icons.tune, (t) => OptionsTab(api: t.api)),
    ],
  ),
];

/// Module top as a production esteira, in the Solumia look: breadcrumb and title, then the stages as a
/// horizontal funnel tapered from the first to the last (the stages before the open one already passed data)
/// and, apart, the tracking and configuration pages. Only the open page stays mounted (as in TabBarView).
class BusinessScreen extends StatefulWidget {
  const BusinessScreen({super.key, required this.api, required this.youtube});

  final ApiEsteira api;
  final ApiYoutube youtube;

  @override
  State<BusinessScreen> createState() => _BusinessScreenState();
}

class _BusinessScreenState extends State<BusinessScreen> {
  late _Page _current = _stages[1];

  void _choose(_Page page) => setState(() => _current = page);

  @override
  Widget build(BuildContext context) => SolumiaScope(
    child: ColoredBox(
      color: SColors.background,
      child: Column(
        children: [
          LayoutBuilder(
            builder: (context, box) {
              final narrow = box.maxWidth < 700;
              final support = _Support(current: _current, estreito: narrow, onChoose: _choose);
              final header = _Header(page: _current, stage: _stages.contains(_current));
              return Padding(
                padding: EdgeInsets.fromLTRB(narrow ? 8 : 24, 12, narrow ? 8 : 24, 12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    if (narrow)
                      header
                    else
                      Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Expanded(child: header),
                          const SizedBox(width: 16),
                          Flexible(child: support),
                        ],
                      ),
                    const SizedBox(height: 12),
                    LayerFunnel(
                      layers: _layers(),
                      maxHeight: narrow ? 60 : 80,
                      minHeight: narrow ? 44 : 52,
                      minLayerWidth: narrow ? 112 : 140,
                    ),
                    if (narrow) ...[
                      const SizedBox(height: 8),
                      SingleChildScrollView(scrollDirection: Axis.horizontal, child: support),
                    ],
                  ],
                ),
              );
            },
          ),
          const Divider(height: 1),
          Expanded(
            child: AnimatedSwitcher(
              duration: const Duration(milliseconds: 180),
              switchInCurve: const Cubic(0.2, 0, 0, 1),
              child: KeyedSubtree(key: ValueKey(_current.titulo), child: _current.construir(widget)),
            ),
          ),
        ],
      ),
    ),
  );

  List<FunnelLayer> _layers() {
    final open = _stages.indexOf(_current);
    final layers = <FunnelLayer>[];
    for (var i = 0; i < _stages.length; i++) {
      final page = _stages[i];
      var state = LayerState.pending;
      if (i < open) state = LayerState.done;
      if (i == open) state = LayerState.active;
      layers.add(
        FunnelLayer(
          title: page.titulo,
          detail: page.subtitulo,
          icon: page.icone,
          state: state,
          onTap: () => _choose(page),
        ),
      );
    }
    return layers;
  }
}

/// Breadcrumb + title of the open page.
class _Header extends StatelessWidget {
  const _Header({required this.page, required this.stage});

  final _Page page;
  final bool stage;

  @override
  Widget build(BuildContext context) {
    final position = stage ? 'etapa ${_stages.indexOf(page) + 1} de ${_stages.length}' : 'apoio';
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        // phone: no breadcrumb, the platform app bar already says Empreendimento
        if (!isPhone(context))
        Text(
          'Empreendimento / Esteira de produção / ${page.titulo}',
          style: SText.bodySm,
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
        ),
        if (!isPhone(context)) const SizedBox(height: 2),
        Row(
          crossAxisAlignment: CrossAxisAlignment.baseline,
          textBaseline: TextBaseline.alphabetic,
          children: [
            Flexible(
              child: Text(page.titulo, style: sHeadlineOf(context), overflow: TextOverflow.ellipsis),
            ),
            const SizedBox(width: 12),
            Flexible(
              child: Text('${page.subtitulo} • $position', style: SText.monoSm, overflow: TextOverflow.ellipsis),
            ),
          ],
        ),
      ],
    );
  }
}

/// Support pages in labeled groups, with buttons smaller than the stages so they do not compete with the flow.
class _Support extends StatelessWidget {
  const _Support({required this.current, this.estreito = false, required this.onChoose});

  final _Page current;
  final bool estreito;
  final ValueChanged<_Page> onChoose;

  @override
  Widget build(BuildContext context) {
    final schema = Theme.of(context).colorScheme;
    if (estreito) {
      return Row(
        mainAxisSize: MainAxisSize.min,
        spacing: 6,
        children: [
          for (final (_, pages) in _support)
            for (final p in pages)
              ChoiceChip(
                avatar: Icon(p.icone, size: 16),
                label: Text(p.titulo),
                tooltip: p.subtitulo,
                selected: identical(p, current),
                showCheckmark: false,
                visualDensity: VisualDensity.compact,
                side: BorderSide(color: schema.outlineVariant),
                onSelected: (_) => onChoose(p),
              ),
        ],
      );
    }
    return Wrap(
      spacing: 16,
      runSpacing: 8,
      children: [
        for (final (label, pages) in _support)
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              _Label(label, label == 'Configuração' ? Icons.settings_outlined : Icons.insights_outlined),
              const SizedBox(height: 6),
              Wrap(
                spacing: 6,
                children: [
                  for (final p in pages)
                    ChoiceChip(
                      avatar: Icon(p.icone, size: 16),
                      label: Text(p.titulo),
                      tooltip: p.subtitulo,
                      selected: identical(p, current),
                      showCheckmark: false,
                      visualDensity: VisualDensity.compact,
                      side: BorderSide(color: schema.outlineVariant),
                      onSelected: (_) => onChoose(p),
                    ),
                ],
              ),
            ],
          ),
      ],
    );
  }
}

class _Label extends StatelessWidget {
  const _Label(this.texto, this.icone);

  final String texto;
  final IconData icone;

  @override
  Widget build(BuildContext context) {
    final tema = Theme.of(context);
    final color = tema.colorScheme.onSurfaceVariant;
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(icone, size: 14, color: color),
        const SizedBox(width: 4),
        Text(
          texto.toUpperCase(),
          style: tema.textTheme.labelSmall?.copyWith(color: color, letterSpacing: 0.8, fontWeight: FontWeight.w600),
        ),
      ],
    );
  }
}
