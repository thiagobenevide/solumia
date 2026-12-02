import 'dart:math';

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
  String? _hovered;
  String? _pinned;

  List<Doc> get _nodes => [for (final n in widget.map['nos'] as List) n as Doc];

  Doc? _node(String? id) => _nodes.where((n) => n['id'] == id).firstOrNull;

  String _origin() {
    final by = widget.map['gerado_por'] == 'claude' ? 'Claude (revisão)' : 'IA local';
    final reason = widget.map['motivo_revisao'];
    final when = 'gerado em ${dataBr(widget.map['data'] as String?)}';
    if (reason == null) return '$by · $when';
    return '$by · a IA local falhou: $reason · $when';
  }

  @override
  Widget build(BuildContext context) {
    final focus = widget.map['ticker'] as String;
    final focusQuote = widget.quotes[focus] as Doc?;
    final shown = _node(_hovered ?? _pinned);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Section(
          title: '$focus · ${widget.map['nome']}',
          subtitle: '${widget.map['setor']} · ${_origin()}',
          stocks: [IconButton(tooltip: 'Gerar de novo', onPressed: widget.onRegenerate, icon: const Icon(Icons.refresh))],
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (focusQuote != null) _QuoteLine(quote: focusQuote),
              Text('${widget.map['resumo']}'),
              const SizedBox(height: 8),
              const _Legend(),
            ],
          ),
        ),
        LayoutBuilder(
          builder: (context, box) {
            final wide = box.maxWidth > 900;
            final graph = _Graph(
              focus: focus,
              name: '${widget.map['nome']}',
              nodes: _nodes,
              quotes: widget.quotes,
              selected: _hovered ?? _pinned,
              logoOf: widget.logoOf,
              onHover: (id) => setState(() => _hovered = id),
              onTap: (id) => setState(() => _pinned = _pinned == id ? null : id),
            );
            final details = _Details(node: shown, quotes: widget.quotes, onFocus: widget.onFocus);
            if (!wide) return Column(children: [graph, details]);
            return Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [Expanded(flex: 3, child: graph), Expanded(flex: 2, child: details)],
            );
          },
        ),
      ],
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

class _Legend extends StatelessWidget {
  const _Legend();

  @override
  Widget build(BuildContext context) => Wrap(
    spacing: 12,
    runSpacing: 4,
    children: [
      for (final impact in const ['positivo', 'negativo', 'misto', 'neutro'])
        Row(mainAxisSize: MainAxisSize.min, children: [
          Container(width: 18, height: 3, color: impactColor(impact)),
          const SizedBox(width: 4),
          Text(impact, style: Theme.of(context).textTheme.bodySmall),
        ]),
      Text('linha contínua = influência forte, pontilhada = fraca ou média · toque num cartão para ver os fatos · arraste para mover, roda para zoom',
          style: Theme.of(context).textTheme.bodySmall),
    ],
  );
}

/// Lanes of the operation-graph style: one band per kind of link, the company in the middle band,
/// cards linked to it by curves (solid = strong influence, dotted = weak or medium).
const _lanes = <(String, List<String>)>[
  ('EMPRESAS NA B3', ['acao', 'setor']),
  ('FUNDOS IMOBILIÁRIOS', ['fii_tijolo', 'fii_papel', 'fii_hibrido']),
  ('EMPRESA', []),
  ('GOVERNO E REGULAÇÃO', ['governo']),
  ('CENÁRIO EXTERNO E COMMODITIES', ['externo', 'commodity']),
  ('OUTROS', ['outro']),
];
const _focusLane = 2;
const _cardW = 176.0;
const _cardH = 46.0;
const _focusW = 260.0;
const _focusH = 58.0;
const _gapX = 22.0;
const _laneH = 92.0;
const _laneGap = 14.0;
const _pad = 24.0;

int _laneOf(String kind) {
  for (final (i, lane) in _lanes.indexed) {
    if (lane.$2.contains(kind)) return i;
  }
  return _lanes.length - 1;
}

class _Layout {
  _Layout(this.lanes, this.cards, this.focus, this.size);

  final List<(String, Rect)> lanes;
  final Map<String, Rect> cards;
  final Rect focus;
  final Size size;
}

_Layout _layout(List<Doc> nodes) {
  final members = [for (final _ in _lanes) <Doc>[]];
  for (final n in nodes) {
    members[_laneOf('${n['tipo']}')].add(n);
  }
  var widest = _focusW;
  for (final m in members) {
    widest = max(widest, m.length * (_cardW + _gapX) - _gapX);
  }
  final width = widest + 2 * _pad + 2 * 16;
  final lanes = <(String, Rect)>[];
  final cards = <String, Rect>{};
  var focus = Rect.zero;
  var y = _pad;
  for (final (i, lane) in _lanes.indexed) {
    final m = members[i];
    if (i != _focusLane && m.isEmpty) continue;
    final band = Rect.fromLTWH(_pad, y, width - 2 * _pad, _laneH);
    lanes.add((lane.$1, band));
    final top = y + 30;
    if (i == _focusLane) {
      focus = Rect.fromLTWH(width / 2 - _focusW / 2, top - 6, _focusW, _focusH);
    } else {
      final row = m.length * (_cardW + _gapX) - _gapX;
      var x = width / 2 - row / 2;
      for (final n in m) {
        cards[n['id'] as String] = Rect.fromLTWH(x, top, _cardW, _cardH);
        x += _cardW + _gapX;
      }
    }
    y += _laneH + _laneGap;
  }
  return _Layout(lanes, cards, focus, Size(width, y - _laneGap + _pad));
}

class _Graph extends StatefulWidget {
  const _Graph({
    required this.focus,
    required this.name,
    required this.nodes,
    required this.quotes,
    required this.selected,
    required this.logoOf,
    required this.onHover,
    required this.onTap,
  });

  final String focus;
  final String name;
  final List<Doc> nodes;
  final Doc quotes;
  final String? selected;
  final ImageProvider Function(String ticker) logoOf;
  final ValueChanged<String?> onHover;
  final ValueChanged<String> onTap;

  @override
  State<_Graph> createState() => _GraphState();
}

class _GraphState extends State<_Graph> {
  final _view = TransformationController();
  Size _viewport = Size.zero;
  Size _canvas = Size.zero;
  bool _fitted = false;

  @override
  void didUpdateWidget(_Graph old) {
    super.didUpdateWidget(old);
    if (old.nodes != widget.nodes) _fitted = false;
  }

  @override
  void dispose() {
    _view.dispose();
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

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final layout = _layout(widget.nodes);
    final height = layout.size.height.clamp(320.0, 620.0);
    return LayoutBuilder(
      builder: (context, box) {
        _viewport = Size(box.maxWidth, height);
        _canvas = layout.size;
        if (!_fitted) {
          _fitted = true;
          WidgetsBinding.instance.addPostFrameCallback((_) => mounted ? _fit() : null);
        }
        return Container(
          height: height,
          margin: const EdgeInsets.only(top: 8),
          clipBehavior: Clip.antiAlias,
          decoration: BoxDecoration(
            color: cs.surfaceContainerLowest,
            borderRadius: BorderRadius.circular(12),
            border: Border.all(color: cs.outlineVariant.withValues(alpha: 0.4)),
          ),
          child: Stack(
            children: [
              Positioned.fill(child: CustomPaint(painter: _DotsPainter(cs.outlineVariant.withValues(alpha: 0.35)))),
              InteractiveViewer(
                transformationController: _view,
                constrained: false,
                minScale: 0.3,
                maxScale: 2.5,
                boundaryMargin: const EdgeInsets.all(400),
                child: SizedBox.fromSize(size: layout.size, child: _canvasStack(context, layout)),
              ),
              Positioned(
                top: 8,
                right: 8,
                child: Card(
                  margin: EdgeInsets.zero,
                  child: Row(mainAxisSize: MainAxisSize.min, children: [
                    IconButton(tooltip: 'Diminuir', visualDensity: VisualDensity.compact, onPressed: () => _zoom(0.8), icon: const Icon(Icons.remove, size: 18)),
                    IconButton(tooltip: 'Ajustar à tela', visualDensity: VisualDensity.compact, onPressed: _fit, icon: const Icon(Icons.fit_screen, size: 18)),
                    IconButton(tooltip: 'Aumentar', visualDensity: VisualDensity.compact, onPressed: () => _zoom(1.25), icon: const Icon(Icons.add, size: 18)),
                  ]),
                ),
              ),
            ],
          ),
        );
      },
    );
  }

  Widget _canvasStack(BuildContext context, _Layout layout) {
    final cs = Theme.of(context).colorScheme;
    return Stack(
      children: [
        Positioned.fill(
          child: CustomPaint(
            painter: _LanesPainter(
              layout: layout,
              nodes: widget.nodes,
              selected: widget.selected,
              band: cs.surfaceContainerLow.withValues(alpha: 0.7),
              border: cs.outlineVariant.withValues(alpha: 0.35),
              label: cs.onSurfaceVariant,
            ),
          ),
        ),
        Positioned.fromRect(
          rect: layout.focus,
          child: _FocusCard(
            ticker: widget.focus,
            name: widget.name,
            quote: widget.quotes[widget.focus] as Doc?,
            logo: widget.logoOf(widget.focus),
          ),
        ),
        for (final n in widget.nodes)
          if (layout.cards[n['id']] != null)
            Positioned.fromRect(
              rect: layout.cards[n['id']]!,
              child: _NodeCard(
                node: n,
                quote: widget.quotes['${n['ticker']}'] as Doc?,
                highlighted: widget.selected == n['id'],
                dimmed: widget.selected != null && widget.selected != n['id'],
                logo: '${n['ticker']}'.isEmpty ? null : widget.logoOf('${n['ticker']}'),
                onHover: widget.onHover,
                onTap: widget.onTap,
              ),
            ),
      ],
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

/// Lane bands with their labels, and the links from the company to each card.
class _LanesPainter extends CustomPainter {
  _LanesPainter({
    required this.layout,
    required this.nodes,
    required this.selected,
    required this.band,
    required this.border,
    required this.label,
  });

  final _Layout layout;
  final List<Doc> nodes;
  final String? selected;
  final Color band;
  final Color border;
  final Color label;

  @override
  void paint(Canvas canvas, Size size) {
    for (final (title, rect) in layout.lanes) {
      final r = RRect.fromRectAndRadius(rect, const Radius.circular(10));
      canvas.drawRRect(r, Paint()..color = band);
      canvas.drawRRect(r, Paint()..color = border..style = PaintingStyle.stroke);
      final text = TextPainter(
        text: TextSpan(text: title, style: TextStyle(fontSize: 9.5, letterSpacing: 1.1, fontWeight: FontWeight.w600, color: label)),
        textDirection: TextDirection.ltr,
      )..layout();
      text.paint(canvas, rect.topLeft + const Offset(10, 7));
    }
    for (final n in nodes) {
      final card = layout.cards[n['id']];
      if (card != null) _link(canvas, n, card);
    }
  }

  void _link(Canvas canvas, Doc n, Rect card) {
    final focus = layout.focus;
    final above = card.center.dy < focus.center.dy;
    final start = Offset(card.center.dx.clamp(focus.left + 16, focus.right - 16), above ? focus.top : focus.bottom);
    final end = above ? card.bottomCenter : card.topCenter;
    final bend = (end.dy - start.dy) / 2;
    final path = Path()
      ..moveTo(start.dx, start.dy)
      ..cubicTo(start.dx, start.dy + bend, end.dx, end.dy - bend, end.dx, end.dy);
    final isSelected = n['id'] == selected;
    final strength = ((n['forca'] as num?) ?? 1).toDouble();
    final alpha = selected == null ? 0.75 : (isSelected ? 1.0 : 0.15);
    final paint = Paint()
      ..color = impactColor(n['impacto'] as String?).withValues(alpha: alpha)
      ..strokeWidth = 0.8 + strength * 0.6 + (isSelected ? 1.2 : 0)
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round;
    if (strength >= 3 || isSelected) {
      canvas.drawPath(path, paint);
      return;
    }
    for (final metric in path.computeMetrics()) {
      for (var d = 0.0; d < metric.length; d += 7) {
        canvas.drawPath(metric.extractPath(d, min(d + 2.5, metric.length)), paint);
      }
    }
    canvas.drawCircle(end, 2.5, Paint()..color = paint.color);
  }

  @override
  bool shouldRepaint(_LanesPainter old) => old.selected != selected || old.nodes != nodes || old.band != band;
}

class _FocusCard extends StatelessWidget {
  const _FocusCard({required this.ticker, required this.name, required this.quote, required this.logo});

  final String ticker;
  final String name;
  final Doc? quote;
  final ImageProvider logo;

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final change = _nn(quote?['variacao_pct']);
    final initials = Text(ticker.substring(0, min(4, ticker.length)), style: TextStyle(fontSize: 10, fontWeight: FontWeight.bold, color: cs.primary));
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10),
      decoration: BoxDecoration(
        color: Color.alphaBlend(cs.primary.withValues(alpha: 0.16), cs.surfaceContainerHigh),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: cs.primary, width: 2),
      ),
      child: Row(children: [
        LogoImage(image: logo, size: 34, fallback: initials),
        const SizedBox(width: 10),
        Expanded(
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(ticker, style: const TextStyle(fontSize: 14, fontWeight: FontWeight.bold)),
              Text(
                change == null ? name : '${pct(change)} hoje · $name',
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(fontSize: 10.5, color: change == null ? cs.onSurfaceVariant : valueColor(change, cs)),
              ),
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
    required this.quote,
    required this.highlighted,
    required this.dimmed,
    required this.logo,
    required this.onHover,
    required this.onTap,
  });

  final Doc node;
  final Doc? quote;
  final bool highlighted;
  final bool dimmed;
  final ImageProvider? logo;
  final ValueChanged<String?> onHover;
  final ValueChanged<String> onTap;

  Widget _badge(Color color) {
    final dot = Container(width: 8, height: 8, decoration: BoxDecoration(color: color, shape: BoxShape.circle));
    final image = logo;
    if (image == null) return dot;
    return LogoImage(image: image, size: 22, fallback: dot);
  }

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final id = node['id'] as String;
    final color = impactColor(node['impacto'] as String?);
    final ticker = '${node['ticker']}';
    final change = _nn(quote?['variacao_pct']);
    final kind = _kindLabels[node['tipo']] ?? 'Outro';
    final title = ticker.isEmpty ? '${node['nome']}' : '$ticker · ${node['nome']}';
    final subtitle = change == null ? '$kind · ${node['impacto']}' : '$kind · ${pct(change)} hoje';
    return MouseRegion(
      cursor: SystemMouseCursors.click,
      onEnter: (_) => onHover(id),
      onExit: (_) => onHover(null),
      child: GestureDetector(
        onTap: () => onTap(id),
        child: AnimatedOpacity(
          duration: const Duration(milliseconds: 150),
          opacity: dimmed ? 0.45 : 1,
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 8),
            decoration: BoxDecoration(
              color: Color.alphaBlend(color.withValues(alpha: highlighted ? 0.24 : 0.10), cs.surfaceContainerHigh),
              borderRadius: BorderRadius.circular(6),
              border: Border.all(color: color.withValues(alpha: highlighted ? 1 : 0.55), width: highlighted ? 2 : 1),
            ),
            child: Row(children: [
              _badge(color),
              const SizedBox(width: 7),
              Expanded(
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(title, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600)),
                    Text(subtitle, maxLines: 1, overflow: TextOverflow.ellipsis, style: TextStyle(fontSize: 9.5, color: color)),
                  ],
                ),
              ),
            ]),
          ),
        ),
      ),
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
