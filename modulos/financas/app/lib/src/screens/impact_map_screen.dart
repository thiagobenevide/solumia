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

const _kindIcons = {
  'acao': Icons.show_chart,
  'fii_tijolo': Icons.apartment,
  'fii_papel': Icons.description_outlined,
  'fii_hibrido': Icons.domain,
  'governo': Icons.account_balance,
  'externo': Icons.public,
  'commodity': Icons.oil_barrel_outlined,
  'setor': Icons.category_outlined,
  'outro': Icons.circle_outlined,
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
      Text('linha mais grossa = influência mais forte · passe o mouse ou toque num nó', style: Theme.of(context).textTheme.bodySmall),
    ],
  );
}

/// Focus in the middle, linked nodes around it grouped by kind; edges colored by impact.
class _Graph extends StatelessWidget {
  const _Graph({
    required this.focus,
    required this.nodes,
    required this.quotes,
    required this.selected,
    required this.logoOf,
    required this.onHover,
    required this.onTap,
  });

  static const double _size = 64;
  static const double _height = 560;

  final String focus;
  final List<Doc> nodes;
  final Doc quotes;
  final String? selected;
  final ImageProvider Function(String ticker) logoOf;
  final ValueChanged<String?> onHover;
  final ValueChanged<String> onTap;

  List<Doc> _ordered() {
    final order = _kindLabels.keys.toList();
    final list = [...nodes];
    list.sort((a, b) => order.indexOf('${a['tipo']}').compareTo(order.indexOf('${b['tipo']}')));
    return list;
  }

  Offset _position(int i, int total, Offset center, double radius) {
    final angle = -pi / 2 + 2 * pi * i / max(total, 1);
    return center + Offset(cos(angle) * radius, sin(angle) * radius);
  }

  @override
  Widget build(BuildContext context) => LayoutBuilder(
    builder: (context, box) {
      final width = box.maxWidth;
      final center = Offset(width / 2, _height / 2);
      final radius = min(width, _height) / 2 - _size;
      final ordered = _ordered();
      final positions = <String, Offset>{};
      for (final (i, n) in ordered.indexed) {
        positions[n['id'] as String] = _position(i, ordered.length, center, radius);
      }
      return SizedBox(
        height: _height,
        child: Stack(
          children: [
            Positioned.fill(
              child: CustomPaint(painter: _EdgesPainter(center: center, nodes: ordered, positions: positions, selected: selected)),
            ),
            _placed(center, _FocusNode(ticker: focus, logo: logoOf(focus))),
            for (final n in ordered)
              _placed(
                positions[n['id']]!,
                _NodeBubble(
                  node: n,
                  quote: quotes['${n['ticker']}'] as Doc?,
                  highlighted: selected == n['id'],
                  logo: '${n['ticker']}'.isEmpty ? null : logoOf('${n['ticker']}'),
                  onHover: onHover,
                  onTap: onTap,
                ),
              ),
          ],
        ),
      );
    },
  );

  Widget _placed(Offset at, Widget child) =>
      Positioned(left: at.dx - 55, top: at.dy - _size / 2, width: 110, child: child);
}

class _EdgesPainter extends CustomPainter {
  _EdgesPainter({required this.center, required this.nodes, required this.positions, required this.selected});

  final Offset center;
  final List<Doc> nodes;
  final Map<String, Offset> positions;
  final String? selected;

  @override
  void paint(Canvas canvas, Size size) {
    for (final n in nodes) {
      final isSelected = n['id'] == selected;
      final alpha = selected == null || isSelected ? 0.85 : 0.25;
      final paint = Paint()
        ..color = impactColor(n['impacto'] as String?).withValues(alpha: alpha)
        ..strokeWidth = 1.5 * ((n['forca'] as num?) ?? 1) + (isSelected ? 1.5 : 0)
        ..style = PaintingStyle.stroke;
      canvas.drawLine(center, positions[n['id']]!, paint);
    }
  }

  @override
  bool shouldRepaint(_EdgesPainter old) => old.selected != selected || old.nodes != nodes;
}

class _FocusNode extends StatelessWidget {
  const _FocusNode({required this.ticker, required this.logo});

  final String ticker;
  final ImageProvider logo;

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final initials = Text(ticker, style: TextStyle(color: cs.onPrimary, fontWeight: FontWeight.bold, fontSize: 12));
    return Column(children: [
      Container(
        width: 64,
        height: 64,
        alignment: Alignment.center,
        decoration: BoxDecoration(shape: BoxShape.circle, color: cs.primary, border: Border.all(color: cs.primary, width: 3)),
        child: LogoImage(image: logo, size: 58, fallback: initials),
      ),
    ]);
  }
}

class _NodeBubble extends StatelessWidget {
  const _NodeBubble({
    required this.node,
    required this.quote,
    required this.highlighted,
    required this.logo,
    required this.onHover,
    required this.onTap,
  });

  final Doc node;
  final Doc? quote;
  final bool highlighted;
  final ImageProvider? logo;
  final ValueChanged<String?> onHover;
  final ValueChanged<String> onTap;

  Widget _avatar(Color color) {
    final ticker = '${node['ticker']}';
    final Widget inside = ticker.isEmpty
        ? Icon(_kindIcons[node['tipo']] ?? Icons.circle_outlined, size: 20, color: color)
        : Text(ticker.length > 4 ? ticker.substring(0, 4) : ticker,
            style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: color));
    final image = logo;
    return Container(
      width: 44,
      height: 44,
      alignment: Alignment.center,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        color: color.withValues(alpha: 0.12),
        border: Border.all(color: color, width: highlighted ? 3 : 1.5),
      ),
      child: image == null ? inside : LogoImage(image: image, size: 38, fallback: inside),
    );
  }

  @override
  Widget build(BuildContext context) {
    final id = node['id'] as String;
    final color = impactColor(node['impacto'] as String?);
    final change = _nn(quote?['variacao_pct']);
    final label = '${node['ticker']}'.isEmpty ? '${node['nome']}' : '${node['ticker']}';
    return MouseRegion(
      cursor: SystemMouseCursors.click,
      onEnter: (_) => onHover(id),
      onExit: (_) => onHover(null),
      child: GestureDetector(
        onTap: () => onTap(id),
        child: Column(children: [
          _avatar(color),
          Text(label, maxLines: 2, overflow: TextOverflow.ellipsis, textAlign: TextAlign.center, style: const TextStyle(fontSize: 11)),
          if (change != null)
            Text(pct(change), style: TextStyle(fontSize: 10, color: valueColor(change, Theme.of(context).colorScheme))),
        ]),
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
