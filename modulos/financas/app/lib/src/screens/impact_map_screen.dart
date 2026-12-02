import 'dart:math';
import 'dart:ui' show PathMetric;

import 'package:agent_core/agent_core.dart';
import 'package:flutter/material.dart';

import '../finance_api.dart';
import '../format.dart';
import 'common.dart';

const _kindLabels = {
  'acao': 'Ação',
  'fii_tijolo': 'FII tijolo',
  'fii_papel': 'FII papel',
  'fii_hibrido': 'FII híbrido',
  'governo': 'Governo',
  'externo': 'Cenário externo',
  'commodity': 'Commodity',
  'setor': 'Setor',
  'outro': 'Outro',
};

Color impactColor(String? impact) => switch (impact) {
  'positivo' => Colors.green,
  'negativo' => Colors.red,
  'misto' => Colors.orange,
  _ => Colors.blueGrey,
};

double? _nn(dynamic v) => (v as num?)?.toDouble();

/// "Impactos" tab: type a ticker and see the impact map.
class ImpactsScreen extends StatefulWidget {
  const ImpactsScreen({super.key, required this.api});

  final FinanceApi api;

  @override
  State<ImpactsScreen> createState() => _ImpactsScreenState();
}

class _ImpactsScreenState extends State<ImpactsScreen> with AutomaticKeepAliveClientMixin {
  final _field = TextEditingController();
  String _ticker = '';

  @override
  bool get wantKeepAlive => true;

  @override
  void dispose() {
    _field.dispose();
    super.dispose();
  }

  void _focus(String ticker) {
    final t = ticker.trim().toUpperCase();
    if (t.isEmpty) return;
    _field.text = t;
    setState(() => _ticker = t);
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    return ListView(
      padding: const EdgeInsets.all(8),
      children: [
        TextField(
          controller: _field,
          textCapitalization: TextCapitalization.characters,
          decoration: InputDecoration(
            prefixIcon: const Icon(Icons.hub_outlined),
            hintText: 'Ticker da empresa (PETR4, BBAS3, VALE3, SBSP3…)',
            border: const OutlineInputBorder(),
            suffixIcon: IconButton(icon: const Icon(Icons.arrow_forward), onPressed: () => _focus(_field.text)),
          ),
          onSubmitted: _focus,
        ),
        const SizedBox(height: 8),
        if (_ticker.isEmpty)
          const Padding(
            padding: EdgeInsets.all(24),
            child: Text(
              'O mapa mostra quem e o que mexe com a cotação da empresa: ações e FIIs ligados a ela, governo '
              '(impostos, MP, PL, regulação), cenário externo e commodities, com as notícias de cada ligação. '
              'É gerado pela IA local ao abrir a empresa e guardado no dia.',
              textAlign: TextAlign.center,
            ),
          ),
        if (_ticker.isNotEmpty) ImpactMapView(key: ValueKey(_ticker), api: widget.api, ticker: _ticker, onFocus: _focus),
      ],
    );
  }
}

/// The impact map of a company opened from its sheet.
class ImpactMapPage extends StatefulWidget {
  const ImpactMapPage({super.key, required this.api, required this.ticker});

  final FinanceApi api;
  final String ticker;

  @override
  State<ImpactMapPage> createState() => _ImpactMapPageState();
}

class _ImpactMapPageState extends State<ImpactMapPage> {
  late String _ticker = widget.ticker.toUpperCase();

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text('Mapa de impactos · $_ticker')),
    body: ListView(
      padding: const EdgeInsets.all(8),
      children: [
        ImpactMapView(key: ValueKey(_ticker), api: widget.api, ticker: _ticker, onFocus: (t) => setState(() => _ticker = t)),
      ],
    ),
  );
}

/// Loads the stored map; when it is not from today, the local LLM generates it on opening.
class ImpactMapView extends StatefulWidget {
  const ImpactMapView({super.key, required this.api, required this.ticker, required this.onFocus});

  final FinanceApi api;
  final String ticker;
  final ValueChanged<String> onFocus;

  @override
  State<ImpactMapView> createState() => _ImpactMapViewState();
}

class _ImpactMapViewState extends State<ImpactMapView> {
  late Future<Doc> _data = _load();

  Future<Doc> _load({bool regenerate = false}) async {
    if (!regenerate) {
      final stored = await widget.api.impactMap(widget.ticker);
      if (stored['atual'] == true) return stored;
    }
    return widget.api.generateImpactMap(widget.ticker);
  }

  void _regenerate() => setState(() { _data = _load(regenerate: true); });

  @override
  Widget build(BuildContext context) => FutureBuilder<Doc>(
    future: _data,
    builder: (context, snap) {
      if (snap.hasError) {
        return Section(
          title: widget.ticker,
          child: Column(children: [
            Text('Não consegui gerar o mapa: ${snap.error}'),
            TextButton.icon(onPressed: _regenerate, icon: const Icon(Icons.refresh), label: const Text('Tentar de novo')),
          ]),
        );
      }
      if (!snap.hasData) {
        return const Padding(
          padding: EdgeInsets.all(32),
          child: Column(children: [
            CircularProgressIndicator(),
            SizedBox(height: 12),
            Text('Buscando as notícias e montando o mapa com a IA local (pode levar alguns minutos)…', textAlign: TextAlign.center),
          ]),
        );
      }
      final d = snap.data!;
      final map = d['mapa'] as Doc?;
      if (map == null) return const Text('Sem mapa.');
      return _MapContent(
        map: map,
        quotes: (d['cotacoes'] as Doc?) ?? const {},
        logoOf: widget.api.logo,
        onFocus: widget.onFocus,
        onRegenerate: _regenerate,
      );
    },
  );
}

/// Groups of the flow: (title, short label, kinds), alternating left and right of the company,
/// the first ones nearest.
const _groups = <(String, String, List<String>)>[
  ('Empresas na B3', 'Empresas', ['acao']),
  ('Setor', 'Setor', ['setor']),
  ('Fundos imobiliários', 'FIIs', ['fii_tijolo', 'fii_papel', 'fii_hibrido']),
  ('Governo e regulação', 'Governo', ['governo']),
  ('Cenário externo', 'Externo', ['externo']),
  ('Commodities', 'Commod.', ['commodity']),
  ('Outros', 'Outros', ['outro']),
];
const _impacts = ['positivo', 'negativo', 'misto', 'neutro'];

const _pad = 36.0;
const _hubD = 60.0;
const _hubGap = 56.0;
const _cardW = 200.0;
const _cardH = 54.0;
const _cardGap = 10.0;
const _groupPad = 10.0;
const _headerH = 46.0;
const _groupW = _cardW + 2 * _groupPad;
const _innerGap = 170.0;
const _colGap = 110.0;
const _centerW = 250.0;
const _focusW = 240.0;
const _focusH = 72.0;
const _radius = 14.0;
const _trunkIn = 24.0;
const _stackGap = 22.0;
const _narrow = 900.0;
/// Below this fit the lane flow gets too small to read (landscape tablets): the column is used.
const _minBoardScale = 0.75;
const _miniSize = Size(150, 92);

int _groupOf(String kind) {
  for (final (i, g) in _groups.indexed) {
    if (g.$3.contains(kind)) return i;
  }
  return _groups.length - 1;
}

double? _changeOf(Doc node, Doc quotes) => _nn((quotes['${node['ticker']}'] as Doc?)?['variacao_pct']);

String _linkCount(int n) => n == 1 ? '1 ligação' : '$n ligações';

String _signed(double v) => v > 0 ? '+${pct(v)}' : pct(v);

/// Text shown on a link: today's change when the node has a quote, otherwise its strength.
String _linkText(Doc node, Doc quotes) {
  final change = _changeOf(node, quotes);
  if (change == null) return 'força ${node['forca']}';
  return _signed(change);
}

/// Impact with the largest summed strength among the nodes.
String _dominant(List<Doc> nodes) {
  final sums = <String, double>{};
  for (final n in nodes) {
    final impact = '${n['impacto']}';
    sums[impact] = (sums[impact] ?? 0) + ((n['forca'] as num?) ?? 1).toDouble();
  }
  var best = 'neutro';
  var top = -1.0;
  for (final e in sums.entries) {
    if (e.value > top) {
      best = e.key;
      top = e.value;
    }
  }
  return best;
}

IconData _impactIcon(String? impact) => switch (impact) {
  'positivo' => Icons.add,
  'negativo' => Icons.remove,
  'misto' => Icons.swap_vert,
  _ => Icons.more_horiz,
};

List<BoxShadow> _shadow(ColorScheme cs) => [
  BoxShadow(color: cs.shadow.withValues(alpha: 0.08), blurRadius: 18, offset: const Offset(0, 6)),
];

DateTime? _day(String? v) => v == null || v.length < 10 ? null : DateTime.tryParse(v.substring(0, 10));

String _dayMonth(DateTime d) => '${d.day.toString().padLeft(2, '0')}/${d.month.toString().padLeft(2, '0')}';

class _MapContent extends StatefulWidget {
  const _MapContent({required this.map, required this.quotes, required this.logoOf, required this.onFocus, required this.onRegenerate});

  final Doc map;
  final Doc quotes;
  final ImageProvider Function(String ticker) logoOf;
  final ValueChanged<String> onFocus;
  final VoidCallback onRegenerate;

  @override
  State<_MapContent> createState() => _MapContentState();
}

class _MapContentState extends State<_MapContent> {
  final _search = TextEditingController();
  final _hidden = <String>{};
  final _collapsed = <String>{};
  String? _hovered;
  String? _pinned;
  String? _impact;
  bool _strongOnly = false;
  int _fitSignal = 0;

  List<Doc> get _nodes => [for (final n in widget.map['nos'] as List) n as Doc];

  Doc? _node(String? id) => _nodes.where((n) => n['id'] == id).firstOrNull;

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  bool _matches(Doc n) {
    final q = _search.text.trim().toLowerCase();
    if (q.isNotEmpty && !'${n['nome']} ${n['ticker']} ${n['relacao']}'.toLowerCase().contains(q)) return false;
    if (_strongOnly && ((n['forca'] as num?) ?? 1) < 3) return false;
    return _impact == null || n['impacto'] == _impact;
  }

  Set<String> _dimmed() {
    final out = <String>{};
    for (final n in _nodes) {
      if (!_matches(n)) out.add(n['id'] as String);
    }
    return out;
  }

  void _reset() => setState(() {
    _search.clear();
    _hidden.clear();
    _collapsed.clear();
    _hovered = null;
    _pinned = null;
    _impact = null;
    _strongOnly = false;
    _fitSignal++;
  });

  void _toggle(Set<String> set, String id) => setState(() {
    if (!set.remove(id)) set.add(id);
  });

  void _pin(String id) => setState(() => _pinned = _pinned == id ? null : id);

  @override
  Widget build(BuildContext context) {
    final nodes = _nodes;
    final visible = nodes.where((n) => !_hidden.contains(n['id'])).toList();
    final selected = _hovered ?? _pinned;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _Header(map: widget.map, quotes: widget.quotes, nodes: nodes, logo: widget.logoOf('${widget.map['ticker']}'), onRegenerate: widget.onRegenerate),
        const SizedBox(height: 10),
        _Timeline(nodes: visible, mapDate: _day(widget.map['data'] as String?), selected: selected, onTap: _pin),
        const SizedBox(height: 10),
        _Toolbar(
          search: _search,
          strongOnly: _strongOnly,
          impact: _impact,
          onSearch: (_) => setState(() {}),
          onStrongOnly: (v) => setState(() => _strongOnly = v),
          onImpact: (v) => setState(() => _impact = v),
          onReset: _reset,
        ),
        _Graph(
          focus: '${widget.map['ticker']}',
          name: '${widget.map['nome']}',
          nodes: visible,
          quotes: widget.quotes,
          selected: selected,
          dimmed: _dimmed(),
          collapsed: _collapsed,
          fitSignal: _fitSignal,
          logoOf: widget.logoOf,
          onHover: (id) => setState(() => _hovered = id),
          onTap: _pin,
          onToggleGroup: (title) => _toggle(_collapsed, title),
        ),
        const SizedBox(height: 10),
        LayoutBuilder(
          builder: (context, box) {
            final pressure = _PressurePanel(nodes: visible);
            final table = _LinksTable(
              nodes: nodes,
              quotes: widget.quotes,
              hidden: _hidden,
              selected: selected,
              onToggle: (id) => _toggle(_hidden, id),
              onTap: _pin,
            );
            if (box.maxWidth < 900) return Column(children: [pressure, const SizedBox(height: 10), table]);
            return Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [Expanded(flex: 4, child: pressure), const SizedBox(width: 10), Expanded(flex: 6, child: table)],
            );
          },
        ),
        _Details(node: _node(selected), quotes: widget.quotes, onFocus: widget.onFocus),
      ],
    );
  }
}

/// Rounded white box with a soft shadow, the base of the header pills and the panels.
class _Pill extends StatelessWidget {
  const _Pill({required this.child, this.padding = const EdgeInsets.symmetric(horizontal: 12, vertical: 8)});

  final Widget child;
  final EdgeInsets padding;

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return Container(
      padding: padding,
      decoration: BoxDecoration(
        color: cs.surfaceContainerLowest,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: cs.outlineVariant.withValues(alpha: 0.4)),
        boxShadow: _shadow(cs),
      ),
      child: child,
    );
  }
}

class _Caption extends StatelessWidget {
  const _Caption(this.label, this.value);

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    mainAxisSize: MainAxisSize.min,
    children: [
      Text(label, style: TextStyle(fontSize: 10.5, color: Theme.of(context).colorScheme.onSurfaceVariant)),
      Text(value, style: const TextStyle(fontWeight: FontWeight.w600)),
    ],
  );
}

/// Company, generation, sector, quote and the link breakdown, like the reference's filter bar.
class _Header extends StatelessWidget {
  const _Header({required this.map, required this.quotes, required this.nodes, required this.logo, required this.onRegenerate});

  final Doc map;
  final Doc quotes;
  final List<Doc> nodes;
  final ImageProvider logo;
  final VoidCallback onRegenerate;

  Map<String, int> _breakdown() {
    final counts = <String, int>{};
    for (final n in nodes) {
      final label = _groups[_groupOf('${n['tipo']}')].$2;
      counts[label] = (counts[label] ?? 0) + 1;
    }
    return counts;
  }

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final ticker = '${map['ticker']}';
    final quote = quotes[ticker] as Doc?;
    final change = _nn(quote?['variacao_pct']);
    final by = map['gerado_por'] == 'claude' ? 'Claude (revisão)' : 'IA local';
    final initials = Text(ticker.substring(0, min(4, ticker.length)), style: TextStyle(fontSize: 10, fontWeight: FontWeight.bold, color: cs.primary));
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Wrap(
          spacing: 10,
          runSpacing: 10,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            _Pill(
              child: Row(mainAxisSize: MainAxisSize.min, children: [
                LogoImage(image: logo, size: 32, fallback: initials),
                const SizedBox(width: 10),
                _Caption(ticker, '${map['nome']}'),
              ]),
            ),
            _Pill(child: _Caption('Gerado em', '${dataBr(map['data'] as String?)} · $by')),
            _Pill(child: _Caption('Setor', '${map['setor']}')),
            if (quote != null)
              _Pill(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
                  Text('Cotação', style: TextStyle(fontSize: 10.5, color: cs.onSurfaceVariant)),
                  Text.rich(TextSpan(children: [
                    TextSpan(text: '${currency(_nn(quote['preco']))}  ', style: const TextStyle(fontWeight: FontWeight.w600)),
                    if (change != null) TextSpan(text: _signed(change), style: TextStyle(color: valueColor(change, cs), fontWeight: FontWeight.w600)),
                  ])),
                ]),
              ),
            _Pill(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
                Text('Ligações', style: TextStyle(fontSize: 10.5, color: cs.onSurfaceVariant)),
                Wrap(spacing: 12, runSpacing: 4, children: [
                  for (final e in _breakdown().entries)
                    Row(mainAxisSize: MainAxisSize.min, children: [
                      Text(e.key, style: const TextStyle(fontWeight: FontWeight.w600)),
                      Container(
                        margin: const EdgeInsets.only(left: 5),
                        padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 1),
                        decoration: BoxDecoration(color: cs.primary.withValues(alpha: 0.12), borderRadius: BorderRadius.circular(6)),
                        child: Text('${e.value}', style: TextStyle(fontSize: 11, color: cs.primary, fontWeight: FontWeight.w600)),
                      ),
                    ]),
                ]),
              ]),
            ),
            FilledButton.icon(
              style: FilledButton.styleFrom(
                backgroundColor: cs.inverseSurface,
                foregroundColor: cs.onInverseSurface,
                padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 18),
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
              ),
              onPressed: onRegenerate,
              icon: const Icon(Icons.refresh, size: 18),
              label: const Text('Gerar de novo'),
            ),
          ],
        ),
        const SizedBox(height: 10),
        Text('${map['resumo']}'),
        if (map['motivo_revisao'] != null)
          Text('A IA local falhou: ${map['motivo_revisao']}', style: TextStyle(fontSize: 11, color: cs.error)),
      ],
    );
  }
}

/// One dot per sourced fact on the days of its headline; the selected link's days get a bracket.
class _Timeline extends StatelessWidget {
  const _Timeline({required this.nodes, required this.mapDate, required this.selected, required this.onTap});

  final List<Doc> nodes;
  final DateTime? mapDate;
  final String? selected;
  final ValueChanged<String> onTap;

  List<(DateTime, Doc, Doc)> _points() {
    final out = <(DateTime, Doc, Doc)>[];
    for (final n in nodes) {
      for (final f in n['fatos'] as List) {
        final day = _day((f as Doc)['data'] as String?);
        if (day != null) out.add((day, n, f));
      }
    }
    return out;
  }

  @override
  Widget build(BuildContext context) {
    final points = _points();
    if (points.isEmpty) return const SizedBox.shrink();
    var first = points.first.$1;
    var last = mapDate ?? points.first.$1;
    for (final p in points) {
      if (p.$1.isBefore(first)) first = p.$1;
      if (p.$1.isAfter(last)) last = p.$1;
    }
    final span = max(1, last.difference(first).inDays);
    return _Pill(
      padding: const EdgeInsets.fromLTRB(14, 8, 14, 6),
      child: Row(children: [
        _Caption('Notícias', '${points.length} fatos'),
        const SizedBox(width: 16),
        Expanded(
          child: LayoutBuilder(
            builder: (context, box) => SizedBox(
              height: 46,
              child: Stack(clipBehavior: Clip.none, children: _marks(context, points, first, span, box.maxWidth)),
            ),
          ),
        ),
      ]),
    );
  }

  List<Widget> _marks(BuildContext context, List<(DateTime, Doc, Doc)> points, DateTime first, int span, double width) {
    final cs = Theme.of(context).colorScheme;
    final scale = _TimeScale(first, span, width - 24);
    final out = <Widget>[];
    final chosen = points.where((p) => p.$2['id'] == selected).toList();
    if (chosen.isNotEmpty) {
      var lo = chosen.first.$1;
      var hi = chosen.first.$1;
      for (final p in chosen) {
        if (p.$1.isBefore(lo)) lo = p.$1;
        if (p.$1.isAfter(hi)) hi = p.$1;
      }
      out.add(Positioned(
        left: scale.x(lo) - 10,
        width: scale.x(hi) - scale.x(lo) + 20,
        top: 0,
        bottom: 0,
        child: Container(
          decoration: BoxDecoration(
            color: cs.primary.withValues(alpha: 0.08),
            border: Border.symmetric(vertical: BorderSide(color: cs.primary, width: 3)),
            borderRadius: BorderRadius.circular(4),
          ),
        ),
      ));
    }
    for (var k = 0; k <= 6; k++) {
      final d = first.add(Duration(days: (span * k / 6).round()));
      out.add(Positioned(
        left: scale.x(d) - 20,
        width: 40,
        top: 22,
        child: Column(children: [
          Text(_dayMonth(d), style: TextStyle(fontSize: 10.5, color: cs.onSurfaceVariant)),
          Container(width: 1, height: 5, color: cs.outlineVariant),
        ]),
      ));
    }
    final perDay = <DateTime, int>{};
    for (final (day, node, fact) in points) {
      final stack = perDay[day] ?? 0;
      perDay[day] = stack + 1;
      final big = node['id'] == selected;
      final size = big ? 12.0 : 8.0;
      out.add(Positioned(
        left: scale.x(day) - size / 2 + stack * 6,
        top: 8 - size / 2,
        child: Tooltip(
          message: '${node['nome']}: ${fact['texto']}',
          child: GestureDetector(
            onTap: () => onTap(node['id'] as String),
            child: Container(
              width: size,
              height: size,
              decoration: BoxDecoration(
                color: impactColor(node['impacto'] as String?).withValues(alpha: 0.85),
                shape: BoxShape.circle,
                border: Border.all(color: cs.surfaceContainerLowest, width: 1.5),
              ),
            ),
          ),
        ),
      ));
    }
    return out;
  }
}

/// Horizontal position of a day on the timeline.
class _TimeScale {
  _TimeScale(this.first, this.span, this.usable);

  final DateTime first;
  final int span;
  final double usable;

  double x(DateTime d) => 12 + usable * d.difference(first).inDays / span;
}

class _Toolbar extends StatelessWidget {
  const _Toolbar({
    required this.search,
    required this.strongOnly,
    required this.impact,
    required this.onSearch,
    required this.onStrongOnly,
    required this.onImpact,
    required this.onReset,
  });

  final TextEditingController search;
  final bool strongOnly;
  final String? impact;
  final ValueChanged<String> onSearch;
  final ValueChanged<bool> onStrongOnly;
  final ValueChanged<String?> onImpact;
  final VoidCallback onReset;

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    const pad = EdgeInsets.symmetric(horizontal: 8, vertical: 2);
    return Wrap(
      spacing: 10,
      runSpacing: 10,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [
        SizedBox(
          width: 240,
          child: TextField(
            controller: search,
            onChanged: onSearch,
            decoration: InputDecoration(
              isDense: true,
              filled: true,
              fillColor: cs.surfaceContainerLowest,
              prefixIcon: const Icon(Icons.search, size: 18),
              hintText: 'Busca rápida',
              border: OutlineInputBorder(borderRadius: BorderRadius.circular(14), borderSide: BorderSide(color: cs.outlineVariant.withValues(alpha: 0.4))),
              enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(14), borderSide: BorderSide(color: cs.outlineVariant.withValues(alpha: 0.4))),
            ),
          ),
        ),
        _Pill(
          padding: pad,
          child: Row(mainAxisSize: MainAxisSize.min, children: [
            Transform.scale(scale: 0.7, child: Switch(value: strongOnly, onChanged: onStrongOnly)),
            const Text('Só fortes'),
            const SizedBox(width: 6),
          ]),
        ),
        _Pill(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 2),
          child: DropdownButton<String?>(
            value: impact,
            underline: const SizedBox.shrink(),
            borderRadius: BorderRadius.circular(12),
            items: [
              const DropdownMenuItem<String?>(value: null, child: Text('Todos os impactos')),
              for (final i in _impacts)
                DropdownMenuItem<String?>(
                  value: i,
                  child: Row(mainAxisSize: MainAxisSize.min, children: [
                    Container(width: 10, height: 10, decoration: BoxDecoration(color: impactColor(i), shape: BoxShape.circle)),
                    const SizedBox(width: 8),
                    Text(i),
                  ]),
                ),
            ],
            onChanged: onImpact,
          ),
        ),
        _Pill(
          padding: EdgeInsets.zero,
          child: TextButton.icon(onPressed: onReset, icon: const Icon(Icons.restart_alt, size: 18), label: const Text('Reset')),
        ),
      ],
    );
  }
}

class _Group {
  _Group(this.title, this.rect, this.members, {required this.left, required this.column, required this.collapsed});

  final String title;
  final Rect rect;
  final List<Doc> members;
  final bool left;
  final int column;
  final bool collapsed;

  bool get outer => column > 0;
}

class _Layout {
  _Layout(this.hub, this.focus, this.groups, this.cards, this.size, {this.trunkX});

  final Rect hub;
  final Rect focus;
  final List<_Group> groups;
  final Map<String, Rect> cards;
  final Size size;

  /// Set by the column layout: x of the trunk that feeds the stacked groups.
  final double? trunkX;
}

List<List<Doc>> _membersByGroup(List<Doc> nodes) {
  final members = <List<Doc>>[];
  for (var i = 0; i < _groups.length; i++) {
    members.add(<Doc>[]);
  }
  for (final n in nodes) {
    members[_groupOf('${n['tipo']}')].add(n);
  }
  return members;
}

/// Narrow screens (phone, tablet upright): hub and company on top, the groups stacked in one
/// column, every card fed by a trunk that drops from the company along the left side.
_Layout _layoutColumn(List<Doc> nodes, Set<String> collapsed) {
  final members = _membersByGroup(nodes);
  const width = 2 * _pad + 2 * _trunkIn + _groupW;
  const x = width - _pad - _groupW;
  final hub = Rect.fromCenter(center: Offset(width / 2, _pad + _hubD / 2), width: _hubD, height: _hubD);
  final focus = Rect.fromLTWH(width / 2 - _focusW / 2, hub.bottom + 40, _focusW, _focusH);
  final groups = <_Group>[];
  final cards = <String, Rect>{};
  var y = focus.bottom + 40;
  for (var i = 0; i < _groups.length; i++) {
    if (members[i].isEmpty) continue;
    final g = _placeGroup(i, members[i], collapsed, cards, x: x, top: y, left: false, column: 0);
    groups.add(g);
    y = g.rect.bottom + _stackGap;
  }
  return _Layout(hub, focus, groups, cards, Size(width, y - _stackGap + _pad), trunkX: x - _trunkIn);
}

double _sideWidth(int columns) => columns == 0 ? 0 : _innerGap + columns * _groupW + (columns - 1) * _colGap;

_Group _placeGroup(int index, List<Doc> members, Set<String> collapsed, Map<String, Rect> cards,
    {required double x, required double top, required bool left, required int column}) {
  final title = _groups[index].$1;
  final closed = collapsed.contains(title);
  var height = _headerH;
  if (!closed) {
    height += members.length * (_cardH + _cardGap) - _cardGap + _groupPad;
    for (final (k, n) in members.indexed) {
      cards[n['id'] as String] = Rect.fromLTWH(x + _groupPad, top + _headerH + k * (_cardH + _cardGap), _cardW, _cardH);
    }
  }
  return _Group(title, Rect.fromLTWH(x, top, _groupW, height), members, left: left, column: column, collapsed: closed);
}

/// Company hub on top, the company card in the center column and one container per group beside it; groups past the first column on each side link from the hub.
_Layout _layout(List<Doc> nodes, Set<String> collapsed) {
  final members = _membersByGroup(nodes);
  final left = <int>[];
  final right = <int>[];
  for (var i = 0; i < _groups.length; i++) {
    if (members[i].isEmpty) continue;
    if (left.length <= right.length) {
      left.add(i);
    } else {
      right.add(i);
    }
  }
  final width = 2 * _pad + _sideWidth(left.length) + _centerW + _sideWidth(right.length);
  final centerX = _pad + _sideWidth(left.length) + _centerW / 2;
  final top = _pad + _hubD + _hubGap;
  final groups = <_Group>[];
  final cards = <String, Rect>{};
  var innerH = _focusH;
  for (final (j, i) in left.indexed) {
    final x = centerX - _centerW / 2 - _innerGap - _groupW - j * (_groupW + _colGap);
    groups.add(_placeGroup(i, members[i], collapsed, cards, x: x, top: top, left: true, column: j));
  }
  for (final (j, i) in right.indexed) {
    final x = centerX + _centerW / 2 + _innerGap + j * (_groupW + _colGap);
    groups.add(_placeGroup(i, members[i], collapsed, cards, x: x, top: top, left: false, column: j));
  }
  for (final g in groups) {
    if (!g.outer) innerH = max(innerH, g.rect.height);
  }
  final focus = Rect.fromLTWH(centerX - _focusW / 2, top + (innerH - _focusH) / 2, _focusW, _focusH);
  final hub = Rect.fromCenter(center: Offset(centerX, _pad + _hubD / 2), width: _hubD, height: _hubD);
  var bottom = focus.bottom;
  for (final g in groups) {
    bottom = max(bottom, g.rect.bottom);
  }
  return _Layout(hub, focus, groups, cards, Size(width, bottom + _pad));
}

/// Scale and offset that fit the whole canvas in the minimap.
(double, Offset) _miniFit(Size canvas) {
  final k = min(_miniSize.width / canvas.width, _miniSize.height / canvas.height);
  return (k, Offset((_miniSize.width - canvas.width * k) / 2, (_miniSize.height - canvas.height * k) / 2));
}

class _Graph extends StatefulWidget {
  const _Graph({
    required this.focus,
    required this.name,
    required this.nodes,
    required this.quotes,
    required this.selected,
    required this.dimmed,
    required this.collapsed,
    required this.fitSignal,
    required this.logoOf,
    required this.onHover,
    required this.onTap,
    required this.onToggleGroup,
  });

  final String focus;
  final String name;
  final List<Doc> nodes;
  final Doc quotes;
  final String? selected;
  final Set<String> dimmed;
  final Set<String> collapsed;
  final int fitSignal;
  final ImageProvider Function(String ticker) logoOf;
  final ValueChanged<String?> onHover;
  final ValueChanged<String> onTap;
  final ValueChanged<String> onToggleGroup;

  @override
  State<_Graph> createState() => _GraphState();
}

class _GraphState extends State<_Graph> with SingleTickerProviderStateMixin {
  final _view = TransformationController();
  late final _flow = AnimationController(vsync: this, duration: const Duration(seconds: 3));
  Size _viewport = Size.zero;
  Size _canvas = Size.zero;
  bool _fitted = false;

  @override
  void didUpdateWidget(_Graph old) {
    super.didUpdateWidget(old);
    if (old.fitSignal != widget.fitSignal) _fitted = false;
  }

  @override
  void dispose() {
    _view.dispose();
    _flow.dispose();
    super.dispose();
  }

  /// Whole map visible, centered (never enlarged past 100%).
  void _fit() {
    if (_viewport.isEmpty || _canvas.isEmpty) return;
    final s = min(1.0, min(_viewport.width / _canvas.width, _viewport.height / _canvas.height));
    final dx = (_viewport.width - _canvas.width * s) / 2;
    final dy = (_viewport.height - _canvas.height * s) / 2;
    _view.value = Matrix4.translationValues(dx, max(dy, 0), 0).multiplied(Matrix4.diagonal3Values(s, s, 1));
  }

  void _zoom(double factor) {
    final c = _viewport.center(Offset.zero);
    final around = Matrix4.translationValues(c.dx, c.dy, 0)
        .multiplied(Matrix4.diagonal3Values(factor, factor, 1))
        .multiplied(Matrix4.translationValues(-c.dx, -c.dy, 0));
    _view.value = around.multiplied(_view.value);
  }

  /// Links keep flowing unless the system asks for reduced motion.
  void _syncFlow(BuildContext context) {
    if (MediaQuery.disableAnimationsOf(context)) {
      _flow.stop();
    } else if (!_flow.isAnimating) {
      _flow.repeat();
    }
  }

  /// Centers the view on a point of the canvas, keeping the zoom.
  void _jump(Offset p) {
    final s = _view.value.getMaxScaleOnAxis();
    _view.value = Matrix4.translationValues(_viewport.width / 2 - p.dx * s, _viewport.height / 2 - p.dy * s, 0)
        .multiplied(Matrix4.diagonal3Values(s, s, 1));
  }

  @override
  Widget build(BuildContext context) {
    _syncFlow(context);
    return LayoutBuilder(
      builder: (context, box) {
        final board = _layout(widget.nodes, widget.collapsed);
        if (box.maxWidth < _narrow || box.maxWidth / board.size.width < _minBoardScale) {
          return _columnView(context, box.maxWidth);
        }
        return _boardView(context, board, box.maxWidth);
      },
    );
  }

  BoxDecoration _board(ColorScheme cs) => BoxDecoration(
    gradient: LinearGradient(
      begin: Alignment.topLeft,
      end: Alignment.bottomRight,
      colors: [cs.surfaceContainerLow, Color.alphaBlend(cs.primary.withValues(alpha: 0.05), cs.surfaceContainerLow)],
    ),
    borderRadius: BorderRadius.circular(18),
    border: Border.all(color: cs.outlineVariant.withValues(alpha: 0.4)),
  );

  /// Phone and tablet: the whole column at the screen's width, no inner pan, so the page
  /// scrolls as usual under the finger.
  Widget _columnView(BuildContext context, double width) {
    final cs = Theme.of(context).colorScheme;
    final layout = _layoutColumn(widget.nodes, widget.collapsed);
    final scale = min(1.25, (width - 2) / layout.size.width);
    return Container(
      margin: const EdgeInsets.only(top: 10),
      clipBehavior: Clip.antiAlias,
      decoration: _board(cs),
      child: Column(children: [
        SizedBox(
          height: layout.size.height * scale,
          child: Stack(children: [
            Positioned.fill(child: CustomPaint(painter: _DotsPainter(cs.outlineVariant.withValues(alpha: 0.35)))),
            Positioned.fill(
              child: FittedBox(child: SizedBox.fromSize(size: layout.size, child: _canvasStack(context, layout))),
            ),
          ]),
        ),
        const Padding(padding: EdgeInsets.fromLTRB(8, 0, 8, 10), child: _Legend()),
      ]),
    );
  }

  /// Wide screens (desktop): the lane flow with pan, zoom and the minimap.
  Widget _boardView(BuildContext context, _Layout layout, double width) {
    final cs = Theme.of(context).colorScheme;
    final height = layout.size.height.clamp(380.0, 660.0);
    final viewport = Size(width, height);
    if (viewport != _viewport) _fitted = false;
    _viewport = viewport;
    _canvas = layout.size;
    if (!_fitted) {
      _fitted = true;
      WidgetsBinding.instance.addPostFrameCallback((_) => mounted ? _fit() : null);
    }
    return Container(
      height: height,
      margin: const EdgeInsets.only(top: 10),
      clipBehavior: Clip.antiAlias,
      decoration: _board(cs),
      child: Stack(
        children: [
          Positioned.fill(child: CustomPaint(painter: _DotsPainter(cs.outlineVariant.withValues(alpha: 0.35)))),
          InteractiveViewer(
            transformationController: _view,
            constrained: false,
            minScale: 0.25,
            maxScale: 2.5,
            boundaryMargin: const EdgeInsets.all(400),
            child: SizedBox.fromSize(size: layout.size, child: _canvasStack(context, layout)),
          ),
          Positioned(
            left: 12,
            bottom: 12,
            child: _MiniMap(view: _view, layout: layout, viewport: _viewport, onZoom: _zoom, onFit: _fit, onJump: _jump),
          ),
          const Positioned(right: 12, bottom: 12, child: _Legend()),
        ],
      ),
    );
  }

  Widget _canvasStack(BuildContext context, _Layout layout) {
    final cs = Theme.of(context).colorScheme;
    final children = <Widget>[
      Positioned.fill(
        child: CustomPaint(
          painter: _FlowPainter(
            layout: layout,
            quotes: widget.quotes,
            selected: widget.selected,
            dimmed: widget.dimmed,
            neutral: cs.outline,
            label: cs.onSurfaceVariant,
            ring: cs.surfaceContainerLowest,
            total: widget.nodes.length,
            flow: _flow,
          ),
        ),
      ),
    ];
    for (final g in layout.groups) {
      children.add(Positioned.fromRect(
        rect: g.rect,
        child: _GroupBox(group: g, onToggle: () => widget.onToggleGroup(g.title)),
      ));
    }
    children.add(Positioned.fromRect(rect: layout.hub, child: _Hub(ticker: widget.focus, logo: widget.logoOf(widget.focus))));
    children.add(Positioned.fromRect(
      rect: layout.focus,
      child: _FocusCard(ticker: widget.focus, name: widget.name, quote: widget.quotes[widget.focus] as Doc?),
    ));
    for (final g in layout.groups) {
      for (final n in g.members) {
        final rect = layout.cards[n['id']];
        if (rect != null) children.add(Positioned.fromRect(rect: rect, child: _card(n)));
      }
    }
    return Stack(children: children);
  }

  Widget _card(Doc n) {
    final id = n['id'] as String;
    final ticker = '${n['ticker']}';
    return _NodeCard(
      node: n,
      change: _changeOf(n, widget.quotes),
      highlighted: widget.selected == id,
      dimmed: widget.dimmed.contains(id) || (widget.selected != null && widget.selected != id),
      logo: ticker.isEmpty ? null : widget.logoOf(ticker),
      onHover: widget.onHover,
      onTap: widget.onTap,
    );
  }
}

/// Dotted background of the viewport (stays still while the map moves, like a drawing board).
class _DotsPainter extends CustomPainter {
  _DotsPainter(this.color);

  final Color color;

  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()..color = color;
    for (var x = 8.0; x < size.width; x += 18) {
      for (var y = 8.0; y < size.height; y += 18) {
        canvas.drawCircle(Offset(x, y), 0.9, paint);
      }
    }
  }

  @override
  bool shouldRepaint(_DotsPainter old) => old.color != color;
}

/// Horizontal from [a] to the column [midX], vertical to [b]'s height, horizontal to [b], with
/// rounded corners.
Path _elbow(Offset a, Offset b, double midX) {
  final path = Path()..moveTo(a.dx, a.dy);
  final dy = b.dy - a.dy;
  if (dy.abs() < 1) return path..lineTo(b.dx, b.dy);
  final sy = dy.sign;
  final sx1 = (midX - a.dx).sign;
  final sx2 = (b.dx - midX).sign;
  final r = min(_radius, min(dy.abs() / 2, min((midX - a.dx).abs(), (b.dx - midX).abs())));
  path
    ..lineTo(midX - sx1 * r, a.dy)
    ..quadraticBezierTo(midX, a.dy, midX, a.dy + sy * r)
    ..lineTo(midX, b.dy - sy * r)
    ..quadraticBezierTo(midX, b.dy, midX + sx2 * r, b.dy)
    ..lineTo(b.dx, b.dy);
  return path;
}

/// Down from [a] to [b]'s height, then right to [b], one rounded corner.
Path _drop(Offset a, Offset b) {
  final r = min(_radius, min((b.dx - a.dx).abs(), (b.dy - a.dy).abs()));
  return Path()
    ..moveTo(a.dx, a.dy)
    ..lineTo(a.dx, b.dy - r)
    ..quadraticBezierTo(a.dx, b.dy, a.dx + r, b.dy)
    ..lineTo(b.dx, b.dy);
}

/// Horizontal from [a] to [b]'s column, then vertical to [b], one rounded corner.
Path _corner(Offset a, Offset b) {
  final sx = (b.dx - a.dx).sign;
  final sy = (b.dy - a.dy).sign;
  final r = min(_radius, min((b.dx - a.dx).abs(), (b.dy - a.dy).abs()));
  return Path()
    ..moveTo(a.dx, a.dy)
    ..lineTo(b.dx - sx * r, a.dy)
    ..quadraticBezierTo(b.dx, a.dy, b.dx, a.dy + sy * r)
    ..lineTo(b.dx, b.dy);
}

/// The links of the flow: hub to company, company to each card of the side groups,
/// hub over the top to the outer groups. Solid = strong influence, dashed = weak or medium.
class _FlowPainter extends CustomPainter {
  _FlowPainter({
    required this.layout,
    required this.quotes,
    required this.selected,
    required this.dimmed,
    required this.neutral,
    required this.label,
    required this.ring,
    required this.total,
    required this.flow,
  }) : super(repaint: flow);

  /// 0→1 every cycle: dashes march, a glowing dot travels each link, the hub ring pulses.
  final Animation<double> flow;
  int _links = 0;

  final _Layout layout;
  final Doc quotes;
  final String? selected;
  final Set<String> dimmed;
  final Color neutral;
  final Color label;
  final Color ring;
  final int total;

  @override
  void paint(Canvas canvas, Size size) {
    final hub = layout.hub;
    final focus = layout.focus;
    _links = 0;
    _pulse(canvas, hub);
    _stroke(canvas, Path()..moveTo(hub.center.dx, hub.bottom)..lineTo(focus.center.dx, focus.top), neutral, 3, faded: false);
    _port(canvas, hub.bottomCenter, neutral);
    _port(canvas, focus.topCenter, neutral);
    _text(canvas, _linkCount(total), Offset(hub.center.dx - 12, (hub.bottom + focus.top) / 2), vertical: true);
    final trunk = layout.trunkX;
    if (trunk != null) {
      for (final g in layout.groups) {
        _column(canvas, g, Offset(trunk, focus.bottom));
      }
      if (layout.groups.isNotEmpty) _port(canvas, Offset(trunk, focus.bottom), neutral);
      return;
    }
    for (final g in layout.groups) {
      if (g.outer) {
        _outer(canvas, g);
      } else {
        _inner(canvas, g);
      }
    }
  }

  double _strength(Doc n) => ((n['forca'] as num?) ?? 1).toDouble();

  bool _faded(Doc n) {
    if (dimmed.contains(n['id'])) return true;
    return selected != null && selected != n['id'];
  }

  void _inner(Canvas canvas, _Group g) {
    final focus = layout.focus;
    final startX = g.left ? focus.left : focus.right;
    final portX = g.left ? g.rect.right : g.rect.left;
    final midX = (startX + portX) / 2;
    if (g.collapsed) {
      final color = impactColor(_dominant(g.members));
      final end = Offset(portX, g.rect.top + _headerH / 2);
      final start = Offset(startX, focus.center.dy);
      _stroke(canvas, _elbow(start, end, midX), color, 3, faded: selected != null);
      _port(canvas, start, color);
      _port(canvas, end, color);
      _text(canvas, _linkCount(g.members.length), Offset((midX + portX) / 2, end.dy - 14));
      return;
    }
    final count = g.members.length;
    for (final (k, n) in g.members.indexed) {
      final card = layout.cards[n['id']];
      if (card == null) continue;
      var startY = focus.center.dy;
      if (count > 1) startY = focus.top + 12 + (focus.height - 24) * k / (count - 1);
      final start = Offset(startX, startY);
      final end = Offset(portX, card.center.dy);
      final color = impactColor(n['impacto'] as String?);
      final faded = _faded(n);
      _stroke(canvas, _elbow(start, end, midX), color, _strength(n), faded: faded, bold: n['id'] == selected);
      _port(canvas, start, color.withValues(alpha: faded ? 0.2 : 1));
      _port(canvas, end, color.withValues(alpha: faded ? 0.2 : 1));
      _text(canvas, _linkText(n, quotes), Offset((midX + portX) / 2, end.dy - 14), faded: faded);
    }
  }

  /// Column layout: down the trunk and right into each card (or the closed group's header).
  void _column(Canvas canvas, _Group g, Offset start) {
    if (g.collapsed) {
      final color = impactColor(_dominant(g.members));
      final end = Offset(g.rect.left, g.rect.top + _headerH / 2);
      _stroke(canvas, _drop(start, end), color, 3, faded: selected != null);
      _port(canvas, end, color);
      return;
    }
    for (final n in g.members) {
      final card = layout.cards[n['id']];
      if (card == null) continue;
      final end = Offset(g.rect.left, card.center.dy);
      final color = impactColor(n['impacto'] as String?);
      final faded = _faded(n);
      _stroke(canvas, _drop(start, end), color, _strength(n), faded: faded, bold: n['id'] == selected);
      _port(canvas, end, color.withValues(alpha: faded ? 0.2 : 1));
    }
  }

  void _outer(Canvas canvas, _Group g) {
    final hub = layout.hub;
    final start = Offset(g.left ? hub.left : hub.right, hub.center.dy + (g.column - 1) * 10);
    final end = g.rect.topCenter;
    final color = impactColor(_dominant(g.members));
    var faded = selected != null;
    for (final n in g.members) {
      if (n['id'] == selected) faded = false;
    }
    _stroke(canvas, _corner(start, end), color, 2, faded: faded);
    _port(canvas, start, color);
    _port(canvas, end, color);
    // Beside the drop to the group, so labels of two outer groups on one side never overlap.
    final toward = g.left ? 46.0 : -46.0;
    _text(canvas, _linkCount(g.members.length), Offset(end.dx + toward, start.dy - 12), faded: faded);
  }

  /// Paths run from the company outwards; the dashes and the dot move back along them, so the
  /// flow reads as each link's influence reaching the company.
  void _stroke(Canvas canvas, Path path, Color color, double strength, {required bool faded, bool bold = false}) {
    var alpha = 0.75;
    if (bold) alpha = 1;
    if (faded) alpha = 0.12;
    final paint = Paint()
      ..color = color.withValues(alpha: alpha)
      ..strokeWidth = 0.8 + strength * 0.5 + (bold ? 1.2 : 0)
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round;
    final seed = (_links++ * 0.37) % 1;
    final solid = strength >= 3 || bold;
    for (final metric in path.computeMetrics()) {
      if (solid) {
        canvas.drawPath(path, paint);
      } else {
        _dashes(canvas, metric, paint);
      }
      if (!faded) _spark(canvas, metric, color, seed);
    }
  }

  void _dashes(Canvas canvas, PathMetric metric, Paint paint) {
    const period = 10.0;
    for (var d = -flow.value * period; d < metric.length; d += period) {
      if (d + 4 <= 0) continue;
      canvas.drawPath(metric.extractPath(max(d, 0), min(d + 4, metric.length)), paint);
    }
  }

  /// Glowing dot traveling the link, each link at its own point of the cycle.
  void _spark(Canvas canvas, PathMetric metric, Color color, double seed) {
    final t = 1 - (flow.value + seed) % 1;
    final at = metric.getTangentForOffset(metric.length * t)?.position;
    if (at == null) return;
    final fade = sin(pi * t);
    canvas.drawCircle(at, 6, Paint()
      ..color = color.withValues(alpha: 0.35 * fade)
      ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 4));
    canvas.drawCircle(at, 2.4, Paint()..color = color.withValues(alpha: fade));
  }

  /// Ring growing and fading around the company logo.
  void _pulse(Canvas canvas, Rect hub) {
    final t = (flow.value * 2) % 1;
    canvas.drawCircle(
      hub.center,
      hub.width / 2 + 4 + 16 * t,
      Paint()
        ..color = neutral.withValues(alpha: 0.45 * (1 - t))
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2,
    );
  }

  void _port(Canvas canvas, Offset at, Color color) {
    canvas.drawCircle(at, 4.5, Paint()..color = ring);
    canvas.drawCircle(at, 3, Paint()..color = color);
  }

  void _text(Canvas canvas, String text, Offset center, {bool vertical = false, bool faded = false}) {
    final painter = TextPainter(
      text: TextSpan(text: text, style: TextStyle(fontSize: 10.5, color: label.withValues(alpha: faded ? 0.3 : 0.9))),
      textDirection: TextDirection.ltr,
    )..layout();
    if (!vertical) {
      painter.paint(canvas, center - Offset(painter.width / 2, painter.height / 2));
      return;
    }
    canvas.save();
    canvas.translate(center.dx, center.dy);
    canvas.rotate(-pi / 2);
    painter.paint(canvas, Offset(-painter.width / 2, -painter.height / 2));
    canvas.restore();
  }

  @override
  bool shouldRepaint(_FlowPainter old) => true;
}

class _Legend extends StatelessWidget {
  const _Legend();

  @override
  Widget build(BuildContext context) => _Pill(
    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
    child: Wrap(spacing: 10, runSpacing: 4, crossAxisAlignment: WrapCrossAlignment.center, children: [
      for (final impact in _impacts)
        Row(mainAxisSize: MainAxisSize.min, children: [
          Container(width: 14, height: 3, color: impactColor(impact)),
          const SizedBox(width: 4),
          Text(impact, style: const TextStyle(fontSize: 10.5)),
        ]),
      const Text('contínua = forte · tracejada = fraca/média', style: TextStyle(fontSize: 10.5)),
    ]),
  );
}

/// Overview of the canvas with the visible area, zoom percent and zoom buttons.
class _MiniMap extends StatelessWidget {
  const _MiniMap({required this.view, required this.layout, required this.viewport, required this.onZoom, required this.onFit, required this.onJump});

  final TransformationController view;
  final _Layout layout;
  final Size viewport;
  final ValueChanged<double> onZoom;
  final VoidCallback onFit;
  final ValueChanged<Offset> onJump;

  void _tap(TapDownDetails d) {
    final (k, offset) = _miniFit(layout.size);
    onJump((d.localPosition - offset) / k);
  }

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return AnimatedBuilder(
      animation: view,
      builder: (context, _) {
        final m = view.value;
        final visible = MatrixUtils.transformRect(Matrix4.inverted(m), Offset.zero & viewport);
        return _Pill(
          padding: const EdgeInsets.fromLTRB(8, 8, 8, 0),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            GestureDetector(
              onTapDown: _tap,
              child: SizedBox.fromSize(
                size: _miniSize,
                child: CustomPaint(painter: _MiniPainter(layout: layout, visible: visible, color: cs.primary, card: cs.outline)),
              ),
            ),
            Row(mainAxisSize: MainAxisSize.min, children: [
              IconButton(visualDensity: VisualDensity.compact, tooltip: 'Diminuir', onPressed: () => onZoom(0.8), icon: const Icon(Icons.remove, size: 16)),
              Text('${(m.getMaxScaleOnAxis() * 100).round()}%', style: const TextStyle(fontSize: 12)),
              IconButton(visualDensity: VisualDensity.compact, tooltip: 'Aumentar', onPressed: () => onZoom(1.25), icon: const Icon(Icons.add, size: 16)),
              IconButton(visualDensity: VisualDensity.compact, tooltip: 'Ajustar à tela', onPressed: onFit, icon: const Icon(Icons.fit_screen, size: 16)),
            ]),
          ]),
        );
      },
    );
  }
}

class _MiniPainter extends CustomPainter {
  _MiniPainter({required this.layout, required this.visible, required this.color, required this.card});

  final _Layout layout;
  final Rect visible;
  final Color color;
  final Color card;

  Rect _scaled(Rect r, double k, Offset offset) => Rect.fromLTWH(offset.dx + r.left * k, offset.dy + r.top * k, r.width * k, r.height * k);

  @override
  void paint(Canvas canvas, Size size) {
    final (k, offset) = _miniFit(layout.size);
    final group = Paint()..color = color.withValues(alpha: 0.14);
    for (final g in layout.groups) {
      canvas.drawRRect(RRect.fromRectAndRadius(_scaled(g.rect, k, offset), const Radius.circular(3)), group);
    }
    for (final r in layout.cards.values) {
      canvas.drawRect(_scaled(r, k, offset), Paint()..color = card.withValues(alpha: 0.45));
    }
    canvas.drawRect(_scaled(layout.focus, k, offset), Paint()..color = color);
    canvas.drawCircle(_scaled(layout.hub, k, offset).center, layout.hub.width * k / 2 + 1, Paint()..color = color);
    final view = _scaled(visible, k, offset).intersect(Offset.zero & size);
    canvas.drawRect(view, Paint()..color = color.withValues(alpha: 0.06));
    canvas.drawRect(view, Paint()..color = color..style = PaintingStyle.stroke..strokeWidth = 1.2);
  }

  @override
  bool shouldRepaint(_MiniPainter old) => old.visible != visible || old.layout != layout;
}

class _GroupBox extends StatelessWidget {
  const _GroupBox({required this.group, required this.onToggle});

  final _Group group;
  final VoidCallback onToggle;

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return Container(
      decoration: BoxDecoration(
        color: cs.surfaceContainerLowest.withValues(alpha: 0.9),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: cs.outlineVariant.withValues(alpha: 0.5)),
        boxShadow: _shadow(cs),
      ),
      alignment: Alignment.topLeft,
      child: SizedBox(
        height: _headerH,
        child: Row(children: [
          const SizedBox(width: 8),
          Material(
            color: cs.primary,
            borderRadius: BorderRadius.circular(9),
            child: InkWell(
              borderRadius: BorderRadius.circular(9),
              onTap: onToggle,
              child: SizedBox(
                width: 30,
                height: 30,
                child: Icon(group.collapsed ? Icons.add : Icons.remove, size: 16, color: cs.onPrimary),
              ),
            ),
          ),
          const SizedBox(width: 12),
          Expanded(child: Text(group.title, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontWeight: FontWeight.w600))),
          Container(
            margin: const EdgeInsets.only(right: 10),
            padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
            decoration: BoxDecoration(color: cs.primary.withValues(alpha: 0.12), borderRadius: BorderRadius.circular(6)),
            child: Text('${group.members.length}', style: TextStyle(fontSize: 11, color: cs.primary, fontWeight: FontWeight.w600)),
          ),
        ]),
      ),
    );
  }
}

/// The company's logo on a ring, the top of the flow.
class _Hub extends StatelessWidget {
  const _Hub({required this.ticker, required this.logo});

  final String ticker;
  final ImageProvider logo;

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final fallback = Container(
      decoration: BoxDecoration(color: cs.primary, shape: BoxShape.circle),
      child: Icon(Icons.hub, color: cs.onPrimary),
    );
    return Tooltip(
      message: ticker,
      child: Container(
        padding: const EdgeInsets.all(5),
        decoration: BoxDecoration(
          color: cs.surfaceContainerLowest,
          shape: BoxShape.circle,
          border: Border.all(color: cs.primary, width: 2.5),
          boxShadow: [BoxShadow(color: cs.primary.withValues(alpha: 0.3), blurRadius: 18)],
        ),
        child: LogoImage(image: logo, size: _hubD - 15, fallback: fallback),
      ),
    );
  }
}

class _FocusCard extends StatelessWidget {
  const _FocusCard({required this.ticker, required this.name, required this.quote});

  final String ticker;
  final String name;
  final Doc? quote;

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final change = _nn(quote?['variacao_pct']);
    var price = name;
    if (quote != null) price = currency(_nn(quote!['preco']));
    return Container(
      padding: const EdgeInsets.fromLTRB(8, 8, 12, 8),
      decoration: BoxDecoration(
        color: cs.surfaceContainerLowest,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: cs.primary, width: 1.5),
        boxShadow: [BoxShadow(color: cs.primary.withValues(alpha: 0.18), blurRadius: 20, offset: const Offset(0, 6))],
      ),
      child: Row(children: [
        Container(
          width: 30,
          height: 30,
          decoration: BoxDecoration(color: Colors.green.shade400, borderRadius: BorderRadius.circular(9)),
          child: const Icon(Icons.business, size: 17, color: Colors.white),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(ticker, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.bold)),
              Text(name, maxLines: 1, overflow: TextOverflow.ellipsis, style: TextStyle(fontSize: 10.5, color: cs.onSurfaceVariant)),
              Row(children: [
                Text(price, style: const TextStyle(fontSize: 11.5)),
                if (change != null) ...[
                  const SizedBox(width: 6),
                  Text(_signed(change), style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600, color: valueColor(change, cs))),
                  Icon(change >= 0 ? Icons.north_east : Icons.south_east, size: 13, color: valueColor(change, cs)),
                ],
              ]),
            ],
          ),
        ),
      ]),
    );
  }
}

class _NodeCard extends StatelessWidget {
  const _NodeCard({
    required this.node,
    required this.change,
    required this.highlighted,
    required this.dimmed,
    required this.logo,
    required this.onHover,
    required this.onTap,
  });

  final Doc node;
  final double? change;
  final bool highlighted;
  final bool dimmed;
  final ImageProvider? logo;
  final ValueChanged<String?> onHover;
  final ValueChanged<String> onTap;

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final id = node['id'] as String;
    final impact = node['impacto'] as String?;
    final color = impactColor(impact);
    final ticker = '${node['ticker']}';
    final kind = _kindLabels[node['tipo']] ?? 'Outro';
    final title = ticker.isEmpty ? '${node['nome']}' : ticker;
    final move = change;
    var subtitle = '$kind · $impact';
    if (ticker.isNotEmpty) subtitle = '${node['nome']}';
    final image = logo;
    return MouseRegion(
      cursor: SystemMouseCursors.click,
      onEnter: (_) => onHover(id),
      onExit: (_) => onHover(null),
      child: GestureDetector(
        onTap: () => onTap(id),
        child: AnimatedOpacity(
          duration: const Duration(milliseconds: 150),
          opacity: dimmed ? 0.4 : 1,
          child: Container(
            padding: const EdgeInsets.fromLTRB(7, 6, 9, 6),
            decoration: BoxDecoration(
              color: Color.alphaBlend(color.withValues(alpha: highlighted ? 0.12 : 0), cs.surfaceContainerLowest),
              borderRadius: BorderRadius.circular(11),
              border: Border.all(color: highlighted ? color : cs.outlineVariant.withValues(alpha: 0.45), width: highlighted ? 1.6 : 1),
              boxShadow: _shadow(cs),
            ),
            child: Row(children: [
              Container(
                width: 24,
                height: 24,
                decoration: BoxDecoration(color: color, borderRadius: BorderRadius.circular(7)),
                child: Icon(_impactIcon(impact), size: 15, color: Colors.white),
              ),
              const SizedBox(width: 9),
              Expanded(
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(title, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600)),
                    Row(children: [
                      Flexible(
                        child: Text(subtitle, maxLines: 1, overflow: TextOverflow.ellipsis, style: TextStyle(fontSize: 10, color: cs.onSurfaceVariant)),
                      ),
                      if (move != null) ...[
                        const SizedBox(width: 5),
                        Text(_signed(move), style: TextStyle(fontSize: 10, fontWeight: FontWeight.w600, color: valueColor(move, cs))),
                        Icon(move >= 0 ? Icons.north_east : Icons.south_east, size: 11, color: valueColor(move, cs)),
                      ],
                    ]),
                  ],
                ),
              ),
              if (image != null) ...[
                const SizedBox(width: 6),
                LogoImage(image: image, size: 20, fallback: const SizedBox.shrink()),
              ],
            ]),
          ),
        ),
      ),
    );
  }
}

/// Panel of the bottom row: icon, title and the content.
class _Panel extends StatelessWidget {
  const _Panel({required this.icon, required this.title, required this.child});

  final IconData icon;
  final String title;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return _Pill(
      padding: const EdgeInsets.all(16),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Row(children: [
          Container(
            width: 32,
            height: 32,
            decoration: BoxDecoration(color: cs.surfaceContainerHigh, borderRadius: BorderRadius.circular(9)),
            child: Icon(icon, size: 18),
          ),
          const SizedBox(width: 12),
          Expanded(child: Text(title, style: Theme.of(context).textTheme.titleMedium)),
        ]),
        const SizedBox(height: 14),
        child,
      ]),
    );
  }
}

/// Summed strength of each impact per group, as stacked bars, with the overall balance.
class _PressurePanel extends StatelessWidget {
  const _PressurePanel({required this.nodes});

  final List<Doc> nodes;

  List<(String, Map<String, double>)> _buckets() {
    final out = <(String, Map<String, double>)>[];
    final index = <String, int>{};
    for (final n in nodes) {
      final label = _groups[_groupOf('${n['tipo']}')].$2;
      if (!index.containsKey(label)) {
        index[label] = out.length;
        out.add((label, <String, double>{}));
      }
      final sums = out[index[label]!].$2;
      final impact = '${n['impacto']}';
      sums[impact] = (sums[impact] ?? 0) + ((n['forca'] as num?) ?? 1).toDouble();
    }
    return out;
  }

  String _verdict(double score) {
    if (score >= 2) return 'Favorável';
    if (score <= -2) return 'Desfavorável';
    return 'Equilibrado';
  }

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final buckets = _buckets();
    final totals = <String, double>{};
    var tallest = 1.0;
    for (final (_, sums) in buckets) {
      var sum = 0.0;
      for (final e in sums.entries) {
        totals[e.key] = (totals[e.key] ?? 0) + e.value;
        sum += e.value;
      }
      tallest = max(tallest, sum);
    }
    final score = (totals['positivo'] ?? 0) - (totals['negativo'] ?? 0);
    return _Panel(
      icon: Icons.stacked_bar_chart,
      title: 'Pressão por grupo',
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Wrap(alignment: WrapAlignment.spaceBetween, runSpacing: 10, children: [
          _Pill(
            padding: const EdgeInsets.fromLTRB(12, 8, 18, 8),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(mainAxisSize: MainAxisSize.min, children: [
                Icon(Icons.balance, size: 14, color: cs.primary),
                const SizedBox(width: 4),
                const Text('Saldo', style: TextStyle(fontSize: 11)),
              ]),
              Text(score > 0 ? '+${score.round()}' : '${score.round()}', style: const TextStyle(fontSize: 28, fontWeight: FontWeight.w500)),
              Text(_verdict(score), style: TextStyle(fontSize: 11, color: cs.onSurfaceVariant)),
            ]),
          ),
          Wrap(spacing: 18, children: [
            for (final impact in const ['positivo', 'negativo', 'misto'])
              Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
                Row(mainAxisSize: MainAxisSize.min, children: [
                  Container(width: 8, height: 8, decoration: BoxDecoration(color: impactColor(impact), borderRadius: BorderRadius.circular(2))),
                  const SizedBox(width: 4),
                  Text(impact, style: TextStyle(fontSize: 11, color: cs.onSurfaceVariant)),
                ]),
                Text('${(totals[impact] ?? 0).round()}', style: const TextStyle(fontSize: 20)),
              ]),
          ]),
        ]),
        const SizedBox(height: 16),
        SizedBox(
          height: 150,
          child: Row(crossAxisAlignment: CrossAxisAlignment.end, children: [
            for (final (label, sums) in buckets)
              Expanded(child: _Bar(label: label, sums: sums, tallest: tallest)),
          ]),
        ),
      ]),
    );
  }
}

class _Bar extends StatelessWidget {
  const _Bar({required this.label, required this.sums, required this.tallest});

  final String label;
  final Map<String, double> sums;
  final double tallest;

  @override
  Widget build(BuildContext context) {
    final segments = <Widget>[];
    for (final impact in _impacts.reversed) {
      final v = sums[impact] ?? 0;
      if (v <= 0) continue;
      segments.add(Container(
        width: 16,
        height: 112 * v / tallest - 2,
        margin: const EdgeInsets.only(top: 2),
        decoration: BoxDecoration(color: impactColor(impact), borderRadius: BorderRadius.circular(4)),
      ));
    }
    return Column(mainAxisAlignment: MainAxisAlignment.end, children: [
      ...segments,
      const SizedBox(height: 8),
      Text(label, maxLines: 1, overflow: TextOverflow.ellipsis, style: TextStyle(fontSize: 11, color: Theme.of(context).colorScheme.onSurfaceVariant)),
    ]);
  }
}

/// Every link as a row: show or hide it on the map, open its facts, sort by today's change.
class _LinksTable extends StatefulWidget {
  const _LinksTable({required this.nodes, required this.quotes, required this.hidden, required this.selected, required this.onToggle, required this.onTap});

  final List<Doc> nodes;
  final Doc quotes;
  final Set<String> hidden;
  final String? selected;
  final ValueChanged<String> onToggle;
  final ValueChanged<String> onTap;

  @override
  State<_LinksTable> createState() => _LinksTableState();
}

class _LinksTableState extends State<_LinksTable> {
  bool _byChange = false;

  List<Doc> _sorted() {
    final out = List<Doc>.of(widget.nodes);
    if (_byChange) {
      out.sort((a, b) => (_changeOf(b, widget.quotes) ?? -999).compareTo(_changeOf(a, widget.quotes) ?? -999));
    } else {
      out.sort((a, b) => ((b['forca'] as num?) ?? 0).compareTo((a['forca'] as num?) ?? 0));
    }
    return out;
  }

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final head = TextStyle(fontSize: 12, color: cs.onSurfaceVariant, fontWeight: FontWeight.w600);
    return _Panel(
      icon: Icons.account_tree_outlined,
      title: 'Visão das ligações',
      child: LayoutBuilder(
        builder: (context, box) {
          final wide = box.maxWidth > 560;
          final kind = box.maxWidth > 420;
          return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Row(children: [
              const SizedBox(width: 54),
              Expanded(flex: 3, child: Text('Ligação', style: head)),
              if (kind) Expanded(flex: 2, child: Text('Tipo', style: head)),
              if (wide) Expanded(flex: 4, child: Text('Relação', style: head)),
              SizedBox(width: 84, child: Text('Impacto', style: head)),
              SizedBox(
                width: 76,
                child: InkWell(
                  onTap: () => setState(() => _byChange = !_byChange),
                  child: Row(mainAxisAlignment: MainAxisAlignment.end, children: [
                    Text('Hoje', style: head),
                    Icon(_byChange ? Icons.expand_more : Icons.unfold_more, size: 16, color: cs.onSurfaceVariant),
                  ]),
                ),
              ),
            ]),
            const SizedBox(height: 4),
            for (final n in _sorted()) _row(context, n, wide: wide, kind: kind),
          ]);
        },
      ),
    );
  }

  Widget _row(BuildContext context, Doc n, {required bool wide, required bool kind}) {
    final cs = Theme.of(context).colorScheme;
    final id = n['id'] as String;
    final impact = n['impacto'] as String?;
    final color = impactColor(impact);
    final ticker = '${n['ticker']}';
    final change = _changeOf(n, widget.quotes);
    final text = TextStyle(fontSize: 12.5, color: widget.hidden.contains(id) ? cs.onSurfaceVariant : cs.onSurface);
    return InkWell(
      borderRadius: BorderRadius.circular(8),
      onTap: () => widget.onTap(id),
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 2),
        decoration: BoxDecoration(
          color: widget.selected == id ? cs.primary.withValues(alpha: 0.08) : null,
          borderRadius: BorderRadius.circular(8),
        ),
        child: Row(children: [
          SizedBox(
            width: 32,
            child: Checkbox(visualDensity: VisualDensity.compact, value: !widget.hidden.contains(id), onChanged: (_) => widget.onToggle(id)),
          ),
          Container(width: 14, height: 3, margin: const EdgeInsets.only(right: 8), color: color),
          Expanded(
            flex: 3,
            child: Text(ticker.isEmpty ? '${n['nome']}' : '$ticker · ${n['nome']}', maxLines: 1, overflow: TextOverflow.ellipsis, style: text),
          ),
          if (kind) Expanded(flex: 2, child: Text(_kindLabels[n['tipo']] ?? 'Outro', maxLines: 1, overflow: TextOverflow.ellipsis, style: text)),
          if (wide) Expanded(flex: 4, child: Text('${n['relacao']}', maxLines: 1, overflow: TextOverflow.ellipsis, style: text)),
          SizedBox(
            width: 84,
            child: Align(
              alignment: Alignment.centerLeft,
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 2),
                decoration: BoxDecoration(color: color.withValues(alpha: 0.85), borderRadius: BorderRadius.circular(20)),
                child: Text('$impact', style: const TextStyle(fontSize: 11, color: Colors.white)),
              ),
            ),
          ),
          SizedBox(
            width: 76,
            child: Text(
              change == null ? '—' : _signed(change),
              textAlign: TextAlign.right,
              style: text.copyWith(color: change == null ? null : valueColor(change, cs)),
            ),
          ),
        ]),
      ),
    );
  }
}

class _QuoteLine extends StatelessWidget {
  const _QuoteLine({required this.quote});

  final Doc quote;

  @override
  Widget build(BuildContext context) {
    final change = _nn(quote['variacao_pct']);
    return Padding(
      padding: const EdgeInsets.only(bottom: 6),
      child: Text.rich(TextSpan(children: [
        TextSpan(text: '${currency(_nn(quote['preco']))}  '),
        TextSpan(text: pct(change), style: TextStyle(color: valueColor(change, Theme.of(context).colorScheme))),
        const TextSpan(text: ' hoje'),
      ])),
    );
  }
}

/// Round logo on a white disc (most logos are drawn for a light background); the initials when the
/// company has no logo or it fails to load.
class LogoImage extends StatelessWidget {
  const LogoImage({super.key, required this.image, required this.size, required this.fallback});

  final ImageProvider image;
  final double size;
  final Widget fallback;

  @override
  Widget build(BuildContext context) => ClipOval(
    child: Image(
      image: image,
      width: size,
      height: size,
      fit: BoxFit.contain,
      frameBuilder: (context, child, frame, _) =>
          frame == null ? fallback : Container(color: Colors.white, padding: EdgeInsets.all(size * 0.08), child: child),
      errorBuilder: (_, _, _) => fallback,
    ),
  );
}

/// What links the node to the company: relation, impact, facts with their headline.
class _Details extends StatelessWidget {
  const _Details({required this.node, required this.quotes, required this.onFocus});

  final Doc? node;
  final Doc quotes;
  final ValueChanged<String> onFocus;

  Widget _fact(BuildContext context, Doc f) {
    final small = Theme.of(context).textTheme.bodySmall;
    final sourced = f['conferir'] != true;
    return ListTile(
      dense: true,
      contentPadding: EdgeInsets.zero,
      leading: Icon(sourced ? Icons.article_outlined : Icons.help_outline, size: 18),
      title: Text('${f['texto']}'),
      subtitle: sourced
          ? Text('${f['fonte'] ?? ''} · ${dataBr(f['data'] as String?)} · ${f['titulo']}', style: small)
          : Text('conhecimento geral, conferir', style: small),
      onTap: sourced ? () => abrirLink(context, '${f['url']}') : null,
    );
  }

  @override
  Widget build(BuildContext context) {
    final n = node;
    if (n == null) {
      return const Section(
        title: 'Detalhes',
        child: Text('Passe o mouse ou toque num nó para ver as notícias e os fatos que o ligam à empresa.'),
      );
    }
    final ticker = '${n['ticker']}';
    final quote = quotes[ticker] as Doc?;
    return Section(
      title: ticker.isEmpty ? '${n['nome']}' : '$ticker · ${n['nome']}',
      subtitle: '${_kindLabels[n['tipo']] ?? n['tipo']} · impacto ${n['impacto']} · força ${n['forca']}/3',
      stocks: [
        if (ticker.isNotEmpty)
          TextButton.icon(onPressed: () => onFocus(ticker), icon: const Icon(Icons.center_focus_strong), label: const Text('Focar')),
      ],
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (quote != null) _QuoteLine(quote: quote),
          Text('${n['relacao']}'),
          const SizedBox(height: 4),
          for (final f in n['fatos'] as List) _fact(context, f as Doc),
        ],
      ),
    );
  }
}
