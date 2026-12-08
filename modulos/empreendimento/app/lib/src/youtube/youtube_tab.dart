import 'package:agent_core/agent_core.dart';
import 'package:flutter/material.dart';

import '../api_esteira.dart';
import '../models.dart';
import '../screens/util.dart';
import '../studio/style_screen.dart';
import '../ui/solumia.dart';
import 'channel_card.dart';
import 'channel_screen.dart';
import 'form.dart';
import 'youtube_api.dart';

/// Channel hub (reference screen 1): KPIs of the operation, search and filters, and a grid of channel cards.
/// Channels come from the notes vault (`/api/youtube`); style, episodes, queue and costs from the esteira
/// ([esteira], optional: offline it shows only the vault). "Importar do Obsidian" brings the vault notes in.
class YoutubeTab extends StatefulWidget {
  const YoutubeTab({super.key, required this.api, this.esteira});

  final ApiYoutube api;
  final ApiEsteira? esteira;

  @override
  State<YoutubeTab> createState() => _YoutubeTabState();
}

class _YoutubeTabState extends State<YoutubeTab> {
  late Future<(Doc, List<Doc>)> _dados = _load();
  late Future<_Esteira> _esteira = _loadEsteira();
  String _query = '';
  String _filter = 'todos';
  bool _grid = true;
  String _sort = 'atividade';

  Future<(Doc, List<Doc>)> _load() async => (await widget.api.schema(), await widget.api.channels());

  Future<_Esteira> _loadEsteira() async {
    final api = widget.esteira;
    if (api == null) return const _Esteira();
    try {
      final results = await Future.wait([api.studioChannels(), api.episodes(), api.queue(), api.costs()]);
      return _Esteira(
        styles: results[0] as List<dynamic>,
        episodes: results[1] as List<EpisodeSummary>,
        queue: results[2] as ProductionQueue,
        costs: results[3] as Json,
      );
    } catch (_) {
      return const _Esteira();
    }
  }

  void _recarregar() => setState(() {
    _dados = _load();
    _esteira = _loadEsteira();
  });

  Future<void> _import() async {
    var replace = false;
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, set) => AlertDialog(
          title: const Text('Importar do Obsidian'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text('Copia Notas/Empreendimento/YouTube do vault para o cofre de notas, no padrão das notas.'),
              CheckboxListTile(
                contentPadding: EdgeInsets.zero,
                value: replace,
                onChanged: (v) => set(() => replace = v ?? false),
                title: const Text('Regravar notas que já existem no cofre'),
              ),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancelar')),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Importar')),
          ],
        ),
      ),
    );
    if (ok != true || !mounted) return;
    await actionWithWarning(context, () async {
      final r = await widget.api.runImport(replace: replace);
      return '${r['importadas']} notas importadas, ${r['puladas']} já existiam';
    });
    _recarregar();
  }

  Future<void> _newChannel(Doc schema) async {
    final r = await abrirTela<Doc>(context, (_) => NoteForm(titulo: 'Novo canal', campos: channelFields(schema, newItem: true)));
    if (r == null || !mounted) return;
    final campos = r['campos'] as Doc;
    await actionWithWarning(context, () async {
      await widget.api.createChannel({
        'slug': campos['slug'],
        'titulo': r['titulo'],
        'nome': campos['nome'],
        if ('${campos['status']}'.isNotEmpty) 'status': campos['status'],
        'tags': r['tags'],
        'corpo': r['corpo'],
      });
      return 'Canal criado';
    });
    _recarregar();
  }

  @override
  Widget build(BuildContext context) => FutureBuilder(
    future: Future.wait([_dados, _esteira]),
    builder: (context, s) {
      if (s.hasError) return ErroComRetry(erro: s.error!, tentar: _recarregar);
      final dados = s.data;
      if (dados == null) return const Center(child: CircularProgressIndicator());
      final (schema, channels) = dados[0] as (Doc, List<Doc>);
      final esteira = dados[1] as _Esteira;
      final visible = _visible(channels, esteira);
      return ListView(
        padding: sPagePadding(context),
        children: [
          _Kpis(esteira: esteira, channels: channels),
          SizedBox(height: isPhone(context) ? 16 : 24),
          _toolbar(schema),
          const SizedBox(height: 16),
          if (channels.isEmpty)
            const Empty('Nenhum canal no cofre. Importe do Obsidian ou crie um.', icone: Icons.smart_display_outlined)
          else
            LayoutBuilder(
              builder: (context, box) {
                final columns = !_grid ? 1 : (box.maxWidth >= 1100 ? 3 : (box.maxWidth >= 700 ? 2 : 1));
                final width = (box.maxWidth - 16 * (columns - 1)) / columns;
                return Wrap(
                  spacing: 16,
                  runSpacing: 16,
                  children: [
                    for (final c in visible) SizedBox(width: width, child: _card(c, schema, esteira)),
                    if (_filter == 'todos' && _query.isEmpty)
                      SizedBox(width: width, child: _AddChannel(onTap: () => _newChannel(schema))),
                  ],
                );
              },
            ),
        ],
      );
    },
  );

  Widget _card(Doc channel, Doc schema, _Esteira esteira) {
    final production = esteira.of('${channel['slug']}');
    final style = production.mainStyle;
    final api = widget.esteira;
    VoidCallback? onStudio;
    if (api != null && style != null) {
      onStudio = () => abrirTela(context, (_) => StyleScreen(api: api, id: style['id'] as String));
    }
    return ChannelCard(
      channel: channel,
      schema: schema,
      production: production,
      onStudio: onStudio,
      onOpen: () async {
        await abrirTela(
          context,
          (_) => ChannelScreen(
            api: widget.api,
            slug: channel['slug'] as String,
            schema: schema,
            esteira: widget.esteira,
            style: production.style,
          ),
          titulo: '${channel['nome'] ?? channel['slug']}',
          icone: Icons.smart_display_outlined,
        );
        _recarregar();
      },
    );
  }

  List<Doc> _visible(List<Doc> channels, _Esteira esteira) {
    final out = <Doc>[];
    final query = _query.toLowerCase();
    for (final c in channels) {
      final text = '${c['nome']} ${c['titulo']} ${c['slug']}'.toLowerCase();
      if (query.isNotEmpty && !text.contains(query)) continue;
      if (_filter == 'ativos' && !isActive(c)) continue;
      if (_filter == 'config' && isActive(c)) continue;
      out.add(c);
    }
    if (_sort == 'nome') {
      out.sort((a, b) => '${a['nome']}'.compareTo('${b['nome']}'));
    } else {
      out.sort((a, b) => esteira.of('${b['slug']}').inProduction.compareTo(esteira.of('${a['slug']}').inProduction));
    }
    return out;
  }

  /// Phone: search with "novo canal" and a menu (import, order, reload), the filters as one chip row.
  Widget _phoneToolbar(Doc schema) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    spacing: 8,
    children: [
      Row(
        spacing: 4,
        children: [
          Expanded(
            child: SizedBox(
              height: 40,
              child: TextField(
                onChanged: (v) => setState(() => _query = v),
                decoration: const InputDecoration(
                  isDense: true,
                  prefixIcon: Icon(Icons.search, size: 18),
                  hintText: 'Buscar canal…',
                ),
              ),
            ),
          ),
          IconButton.filled(tooltip: 'Novo canal', onPressed: () => _newChannel(schema), icon: const Icon(Icons.add)),
          PopupMenuButton<String>(
            tooltip: 'Mais',
            onSelected: _phoneAction,
            itemBuilder: (_) => [
              const PopupMenuItem(value: 'import', child: Text('Importar do Obsidian')),
              CheckedPopupMenuItem(value: 'atividade', checked: _sort == 'atividade', child: const Text('Ordenar: atividade')),
              CheckedPopupMenuItem(value: 'nome', checked: _sort == 'nome', child: const Text('Ordenar: nome')),
              const PopupMenuItem(value: 'reload', child: Text('Recarregar')),
            ],
          ),
        ],
      ),
      SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        child: Row(
          spacing: 8,
          children: [
            for (final (id, label) in const [('todos', 'Todos'), ('ativos', 'Ativos'), ('config', 'Em configuração')])
              FilterChip(
                label: Text(label),
                selected: _filter == id,
                showCheckmark: _filter == id,
                onSelected: (_) => setState(() => _filter = id),
              ),
          ],
        ),
      ),
    ],
  );

  void _phoneAction(String action) {
    if (action == 'import') _import();
    if (action == 'reload') _recarregar();
    if (action == 'atividade' || action == 'nome') setState(() => _sort = action);
  }

  Widget _toolbar(Doc schema) => isPhone(context) ? _phoneToolbar(schema) : Wrap(
    spacing: 8,
    runSpacing: 8,
    crossAxisAlignment: WrapCrossAlignment.center,
    children: [
      SizedBox(
        width: 260,
        height: 40,
        child: TextField(
          onChanged: (v) => setState(() => _query = v),
          decoration: const InputDecoration(
            isDense: true,
            prefixIcon: Icon(Icons.search, size: 18),
            hintText: 'Buscar canal…',
          ),
        ),
      ),
      for (final (id, label) in const [('todos', 'Todos'), ('ativos', 'Ativos'), ('config', 'Em configuração')])
        FilterChip(
          label: Text(label),
          selected: _filter == id,
          showCheckmark: _filter == id,
          onSelected: (_) => setState(() => _filter = id),
        ),
      SegmentedButton<bool>(
        showSelectedIcon: false,
        segments: const [
          ButtonSegment(value: true, icon: Icon(Icons.grid_view, size: 18), tooltip: 'Grade'),
          ButtonSegment(value: false, icon: Icon(Icons.view_list, size: 18), tooltip: 'Lista'),
        ],
        selected: {_grid},
        onSelectionChanged: (v) => setState(() => _grid = v.first),
      ),
      DropdownButton<String>(
        value: _sort,
        underline: const SizedBox.shrink(),
        items: const [
          DropdownMenuItem(value: 'atividade', child: Text('Ordenar: atividade')),
          DropdownMenuItem(value: 'nome', child: Text('Ordenar: nome')),
        ],
        onChanged: (v) => setState(() => _sort = v ?? 'atividade'),
      ),
      const SizedBox(width: 16),
      OutlinedButton.icon(
        onPressed: _import,
        icon: const Icon(Icons.upload_file, size: 18),
        label: const Text('Importar do Obsidian'),
      ),
      FilledButton.icon(
        onPressed: () => _newChannel(schema),
        icon: const Icon(Icons.add, size: 18),
        label: const Text('Novo canal'),
      ),
      IconButton(onPressed: _recarregar, icon: const Icon(Icons.refresh), tooltip: 'Recarregar'),
    ],
  );
}

/// Esteira data of the hub; empty when the esteira does not answer.
class _Esteira {
  const _Esteira({this.styles = const [], this.episodes = const [], this.queue, this.costs});

  final List<dynamic> styles;
  final List<EpisodeSummary> episodes;
  final ProductionQueue? queue;
  final Json? costs;

  ChannelProduction of(String slug) {
    Json? style;
    for (final s in styles) {
      if ((s as Json)['canal'] == slug) style = s;
    }
    final mine = <EpisodeSummary>[];
    for (final e in episodes) {
      if (e.channel == slug) mine.add(e);
    }
    return ChannelProduction(style: style, episodes: mine);
  }
}

/// Four KPI cards of the operation: in production, ready, queue and Claude cost.
class _Kpis extends StatelessWidget {
  const _Kpis({required this.esteira, required this.channels});

  final _Esteira esteira;
  final List<Doc> channels;

  @override
  Widget build(BuildContext context) {
    var production = 0, ready = 0, errors = 0;
    for (final e in esteira.episodes) {
      if (e.prog.finalReady) {
        ready++;
      } else {
        production++;
        if (e.prog.erro != null) errors++;
      }
    }
    var running = 0, queued = 0;
    for (final t in esteira.queue?.tasks ?? const <Task>[]) {
      if (t.state == 'rodando') running++;
      if (t.state == 'na fila') queued++;
    }
    var active = 0;
    for (final c in channels) {
      if (isActive(c)) active++;
    }
    final costs = esteira.costs;
    final cards = [
      MetricCard(
        label: 'Em produção',
        value: '$production vídeos',
        detail: errors > 0 ? '$errors com erro' : '$active de ${channels.length} canais ativos',
        color: errors > 0 ? null : SColors.text,
      ),
      MetricCard(label: 'Prontos', value: '$ready', detail: 'final.mp4 gerado', color: SColors.success),
      MetricCard(label: 'Fila da máquina', value: '${running + queued} jobs', detail: '$running rodando • $queued na fila'),
      MetricCard(
        label: 'Custo Claude',
        value: dollars(costs?['total'] as num?, places: 2),
        detail: 'hoje ${dollars(costs?['hoje'] as num?, places: 2)} • o resto é LLM local',
      ),
    ];
    return LayoutBuilder(
      builder: (context, box) {
        final columns = box.maxWidth >= 900 ? 4 : 2;
        final width = (box.maxWidth - 16 * (columns - 1)) / columns;
        return Wrap(
          spacing: 16,
          runSpacing: 16,
          children: [for (final c in cards) SizedBox(width: width, child: c)],
        );
      },
    );
  }
}

/// Dashed "add channel" card closing the grid.
class _AddChannel extends StatelessWidget {
  const _AddChannel({required this.onTap});

  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => InkWell(
    onTap: onTap,
    borderRadius: sCardRadius,
    child: Container(
      height: 300,
      decoration: BoxDecoration(
        borderRadius: sCardRadius,
        border: Border.all(color: SColors.borderStrong),
      ),
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          const Icon(Icons.add, size: 28, color: SColors.textSecondary),
          const SizedBox(height: 8),
          Text('Adicionar canal', style: SText.titleMd),
          const SizedBox(height: 4),
          Text('Crie a identidade e as playlists do novo canal', style: SText.bodySm),
        ],
      ),
    ),
  );
}

/// Channel form fields; the identifier (folder) can only be chosen when creating.
List<Doc> channelFields(Doc schema, {bool newItem = false}) => [
  if (newItem) {'nome': 'slug', 'rotulo': 'Identificador (pasta, ex.: finlumia)', 'tipo': 'texto', 'opcoes': []},
  {'nome': 'nome', 'rotulo': 'Nome do canal', 'tipo': 'texto', 'opcoes': []},
  {'nome': 'status', 'rotulo': 'Status', 'tipo': 'opcoes', 'opcoes': schema['status_canal']},
];
