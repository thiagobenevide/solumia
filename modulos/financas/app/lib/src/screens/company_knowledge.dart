import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../format.dart';
import 'common.dart';

/// One step of understanding inside an area: shown as a node of the funnel.
class _Step {
  const _Step(this.label, this.done, this.hint);

  final String label;
  final bool done;
  final String hint;
}

/// A knowledge area: a funnel from the basics to the deepest step.
class _Area {
  const _Area(this.key, this.title, this.subtitle, this.tab, this.steps);

  final String key;
  final String title;
  final String subtitle;
  final int tab;
  final List<_Step> steps;

  int get doneCount => steps.where((s) => s.done).length;
  bool get complete => doneCount == steps.length;
}

/// A decision and the areas it depends on.
class _Decision {
  const _Decision(this.label, this.icon, this.areas);

  final String label;
  final IconData icon;
  final List<String> areas;
}

const _decisions = [
  _Decision('Acompanhar', Icons.visibility_outlined, ['negocio', 'acompanhamento']),
  _Decision('Comprar', Icons.trending_up, ['negocio', 'numeros', 'questionario', 'preco']),
  _Decision('Vender', Icons.trending_down, ['negocio', 'acompanhamento', 'preco']),
];

bool _filled(dynamic v) => v is String && v.trim().isNotEmpty;

bool _hasReport(List reports, Set<String> kinds) {
  for (final r in reports) {
    if (kinds.contains((r as Doc)['tipo'])) return true;
  }
  return false;
}

List<_Area> _areas(Doc a) {
  final e = a['empresa'] as Doc;
  final v = a['valuation'] as Doc;
  final q = a['questionario'] as Doc;
  final statements = a['demonstrativos'] as List;
  final checks = a['checagens'] as List;
  final reports = e['relatorios'] as List;
  final answered = (q['respondidas'] as num?) ?? 0;
  final total = (q['total'] as num?) ?? 0;
  var checksEvaluated = checks.isNotEmpty;
  for (final c in checks) {
    if ((c as Doc)['ok'] == null) checksEvaluated = false;
  }
  return [
    _Area('negocio', 'Negócio', 'o que a empresa faz e por que investir', 2, [
      _Step('O que faz', _filled(e['descricao']), 'descreva o negócio no cadastro'),
      _Step('Setor', a['setor'] != null, 'cadastre o setor "${e['setor']}"'),
      _Step('Tese', _filled(e['tese']), 'escreva a tese de investimento'),
      _Step('Riscos', _filled(e['riscos']), 'liste os riscos'),
    ]),
    _Area('numeros', 'Números', 'demonstrativos e indicadores', 3, [
      _Step('DRE', statements.isNotEmpty, 'importe pela CVM ou preencha um ano'),
      _Step('3+ anos', statements.length >= 3, 'complete pelo menos 3 anos de histórico'),
      _Step('Indicadores', (a['indicadores'] as List).isNotEmpty, 'os indicadores saem dos demonstrativos'),
      _Step('Checagens', checksEvaluated, 'faltam dados para todas as checagens'),
    ]),
    _Area('questionario', 'Questionário', '$answered de $total perguntas respondidas', 5, [
      _Step('Iniciado', answered > 0, 'responda a primeira pergunta'),
      _Step('Metade', total > 0 && answered * 2 >= total, 'responda metade das perguntas'),
      _Step('Completo', total > 0 && answered >= total, 'responda todas as perguntas'),
      _Step('Nota', q['nota'] != null, 'a nota sai das respostas'),
    ]),
    _Area('acompanhamento', 'Acompanhamento', 'relatórios lidos e anotações', 6, [
      _Step('Relatório', reports.isNotEmpty, 'anexe um relatório'),
      _Step('DFP', _hasReport(reports, {'dfp'}), 'anexe a DFP anual'),
      _Step('Trimestre', _hasReport(reports, {'itr', 'release'}), 'anexe ITR ou release'),
      _Step('Anotações', (e['anotacoes'] as List).isNotEmpty, 'registre o que aprendeu'),
    ]),
    _Area('preco', 'Preço', 'quanto vale e quanto custa', 2, [
      _Step('Cotação', v['cotacao'] != null, 'atualize pela CVM'),
      _Step('Múltiplos', v['pl'] != null || v['pvp'] != null, 'faltam lucro ou patrimônio'),
      _Step('Preço justo', v['preco_graham'] != null || v['preco_bazin'] != null, 'faltam LPA, VPA ou dividendos'),
      _Step('Preço teto', v['preco_teto'] != null, 'falta o preço teto'),
    ]),
  ];
}

const _wideCutoff = 900.0;

/// First tab of the company: what is already understood and what is missing to decide.
class KnowledgeSummary extends StatelessWidget {
  const KnowledgeSummary({super.key, required this.a});

  final Doc a;

  @override
  Widget build(BuildContext context) {
    final areas = _areas(a);
    final byKey = {for (final ar in areas) ar.key: ar};
    var done = 0;
    var total = 0;
    _Area? focus;
    for (final ar in areas) {
      done += ar.doneCount;
      total += ar.steps.length;
      if (focus == null && !ar.complete) focus = ar;
    }
    final theme = Theme.of(context);
    final verdict = a['veredito'] as String;
    return LayoutBuilder(
      builder: (context, c) => Center(
      child: ConstrainedBox(
        constraints: BoxConstraints(maxWidth: c.maxWidth >= _wideCutoff ? 1200 : 760),
        child: ListView(
          padding: EdgeInsets.fromLTRB(c.maxWidth < 600 ? 8 : 16, 16, c.maxWidth < 600 ? 8 : 16, 24),
          children: [
            Text('CONHECIMENTO',
                style: theme.textTheme.labelSmall?.copyWith(color: theme.colorScheme.primary, letterSpacing: 1.2)),
            Wrap(
              spacing: 8,
              runSpacing: 4,
              crossAxisAlignment: WrapCrossAlignment.center,
              alignment: WrapAlignment.spaceBetween,
              children: [
                TweenAnimationBuilder<int>(
                    tween: IntTween(begin: 0, end: done),
                    duration: const Duration(milliseconds: 1100),
                    curve: Curves.easeOutCubic,
                    builder: (context, value, _) => Text('$value de $total pontos compreendidos',
                        style: theme.textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w700)),
                ),
                Chip(
                  avatar: Icon(Icons.verified_outlined, size: 16, color: verdictColor(verdict)),
                  label: Text(a['nota_final'] == null ? verdict : '$verdict · ${number(nn(a['nota_final']), decimals: 0)}'),
                  visualDensity: VisualDensity.compact,
                ),
              ],
            ),
            const SizedBox(height: 12),
            IntrinsicHeight(
              child: Row(
                spacing: 8,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  for (final d in _decisions) Expanded(child: _DecisionCard(decision: d, areas: byKey)),
                ],
              ),
            ),
            const SizedBox(height: 20),
            Text('ÁREAS DE CONHECIMENTO',
                style: theme.textTheme.labelSmall?.copyWith(color: theme.colorScheme.outline, letterSpacing: 1.2)),
            const SizedBox(height: 8),
            _areaGrid(areas, focus, c.maxWidth),
          ],
        ),
      ),
      ),
    );
  }

  /// One column on phone and portrait tablet; two columns from [_wideCutoff] on.
  Widget _areaGrid(List<_Area> areas, _Area? focus, double width) {
    final cards = <Widget>[];
    for (final (i, ar) in areas.indexed) {
      cards.add(_AreaCard(area: ar, focused: identical(ar, focus), order: i));
    }
    if (width < _wideCutoff) return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: cards);
    return LayoutBuilder(
      builder: (context, c) => Wrap(
        spacing: 12,
        children: [
          for (final card in cards) SizedBox(width: (c.maxWidth - 12) / 2, child: card),
        ],
      ),
    );
  }
}

class _DecisionCard extends StatelessWidget {
  const _DecisionCard({required this.decision, required this.areas});

  final _Decision decision;
  final Map<String, _Area> areas;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    var done = 0;
    var total = 0;
    for (final key in decision.areas) {
      done += areas[key]!.doneCount;
      total += areas[key]!.steps.length;
    }
    final ready = done == total;
    final percent = total == 0 ? 0 : (done * 100 / total).round();
    final color = ready ? Colors.green : theme.colorScheme.primary;
    return Card(
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            TweenAnimationBuilder<int>(
              tween: IntTween(begin: 0, end: percent),
              duration: const Duration(milliseconds: 1200),
              curve: Curves.easeOutCubic,
              builder: (context, value, _) => FittedBox(
                fit: BoxFit.scaleDown,
                alignment: Alignment.centerLeft,
                child: Text('$value%', style: theme.textTheme.headlineMedium?.copyWith(color: color, fontWeight: FontWeight.w700)),
              ),
            ),
            Row(
              spacing: 4,
              children: [
                Icon(decision.icon, size: 14, color: theme.colorScheme.outline),
                Flexible(child: Text(decision.label, style: theme.textTheme.bodySmall, overflow: TextOverflow.ellipsis)),
              ],
            ),
            Text(ready ? 'pronto para decidir' : 'faltam ${total - done}',
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: theme.textTheme.labelSmall?.copyWith(color: theme.colorScheme.outline)),
          ],
        ),
      ),
    );
  }
}

class _AreaCard extends StatefulWidget {
  const _AreaCard({required this.area, required this.focused, required this.order});

  final _Area area;
  final bool focused;
  final int order;

  @override
  State<_AreaCard> createState() => _AreaCardState();
}

class _AreaCardState extends State<_AreaCard> with TickerProviderStateMixin {
  static const _growTime = 1100;
  static const _stagger = 140;

  late final AnimationController _grow;
  late final AnimationController _flow;
  late final Animation<double> _growCurve;

  _Area get area => widget.area;
  bool get focused => widget.focused;

  @override
  void initState() {
    super.initState();
    final delay = widget.order * _stagger;
    _grow = AnimationController(vsync: this, duration: Duration(milliseconds: _growTime + delay));
    _growCurve = CurvedAnimation(
      parent: _grow,
      curve: Interval(delay / (_growTime + delay), 1, curve: Curves.easeOutCubic),
    );
    _flow = AnimationController(vsync: this, duration: const Duration(milliseconds: 2800));
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (MediaQuery.disableAnimationsOf(context)) {
      _grow.value = 1;
      _flow.stop();
      return;
    }
    if (_grow.value == 0 && !_grow.isAnimating) _grow.forward();
    if (!_flow.isAnimating) _flow.repeat();
  }

  @override
  void dispose() {
    _grow.dispose();
    _flow.dispose();
    super.dispose();
  }

  String _pendingText() {
    final hints = <String>[];
    for (final s in area.steps) {
      if (!s.done) hints.add(s.hint);
    }
    return hints.isEmpty ? 'Área compreendida' : 'Próximo: ${hints.first}';
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final cs = theme.colorScheme;
    final pending = area.steps.length - area.doneCount;
    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: BorderSide(color: focused ? cs.primary.withValues(alpha: 0.6) : cs.outlineVariant.withValues(alpha: 0.4),
            width: focused ? 1.5 : 1),
      ),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: () => DefaultTabController.of(context).animateTo(area.tab),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 14, 16, 14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(area.title, style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
                        Text(area.subtitle, style: theme.textTheme.bodySmall?.copyWith(color: cs.outline)),
                      ],
                    ),
                  ),
                  _Badge(
                    text: pending == 0 ? 'compreendida' : '$pending pendente${pending > 1 ? 's' : ''}',
                    color: pending == 0 ? Colors.green : cs.error,
                  ),
                ],
              ),
              const SizedBox(height: 12),
              SizedBox(
                height: 86,
                child: CustomPaint(
                  painter: _FunnelPainter(
                    grow: _growCurve,
                    flow: _flow,
                    steps: area.steps,
                    primary: cs.primary,
                    complete: Colors.green,
                    track: cs.outlineVariant,
                    labelStyle: theme.textTheme.labelSmall ?? const TextStyle(fontSize: 11),
                    mutedColor: cs.outline,
                  ),
                ),
              ),
              const SizedBox(height: 8),
              Row(
                children: [
                  Expanded(
                    child: Text(_pendingText(),
                        style: theme.textTheme.bodySmall?.copyWith(color: cs.outline), overflow: TextOverflow.ellipsis),
                  ),
                  _Badge(text: '${area.doneCount}/${area.steps.length}', color: cs.primary),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _Badge extends StatelessWidget {
  const _Badge({required this.text, required this.color});

  final String text;
  final Color color;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
    decoration: BoxDecoration(color: color.withValues(alpha: 0.1), borderRadius: BorderRadius.circular(20)),
    child: Text(text, style: Theme.of(context).textTheme.labelSmall?.copyWith(color: color, fontWeight: FontWeight.w600)),
  );
}

/// Horizontal funnel: a band that narrows from the first step to the last, filled up to
/// the last consecutive step understood; green when the whole area is understood.
class _FunnelPainter extends CustomPainter {
  _FunnelPainter({
    required this.grow,
    required this.flow,
    required this.steps,
    required this.primary,
    required this.complete,
    required this.track,
    required this.labelStyle,
    required this.mutedColor,
  }) : super(repaint: Listenable.merge([grow, flow]));

  /// 0 → 1 once, when the card appears: the band fills up to the last step reached.
  final Animation<double> grow;

  /// 0 → 1 in a loop: particles running through the understood steps.
  final Animation<double> flow;
  final List<_Step> steps;
  final Color primary;
  final Color complete;
  final Color track;
  final TextStyle labelStyle;
  final Color mutedColor;

  static const _bandHeight = 58.0;
  static const _maxHalf = 22.0;
  static const _minHalf = 3.0;
  static const _pad = 18.0;
  static const _particlesPerSegment = 7;

  double _x(int i, Size size) => _pad + i * (size.width - 2 * _pad) / (steps.length - 1);

  double _half(int i) => _minHalf + (_maxHalf - _minHalf) * (1 - i / (steps.length - 1));

  int _reached() {
    var last = -1;
    for (var i = 0; i < steps.length; i++) {
      if (!steps[i].done) break;
      last = i;
    }
    return last;
  }

  /// Half height of the band at [x], following the same easing as the segment curves.
  double _halfAt(double x, Size size) {
    final span = (size.width - 2 * _pad) / (steps.length - 1);
    var j = ((x - _pad) / span).floor();
    if (j < 0) j = 0;
    if (j > steps.length - 2) j = steps.length - 2;
    var t = (x - _x(j, size)) / span;
    if (t < 0) t = 0;
    if (t > 1) t = 1;
    final eased = t * t * (3 - 2 * t);
    return _half(j) + (_half(j + 1) - _half(j)) * eased;
  }

  void _particles(Canvas canvas, Size size, double cy, int reached, double fillX, bool allDone) {
    if (reached < 1) return;
    final start = _x(0, size);
    final end = _x(reached, size);
    final lastStart = _x(steps.length - 2, size);
    final count = _particlesPerSegment * reached;
    for (var k = 0; k < count; k++) {
      final phase = (flow.value + k / count) % 1.0;
      final x = start + phase * (end - start);
      if (x > fillX) continue;
      final lane = math.sin(k * 2.399) * 0.62;
      final y = cy + lane * _halfAt(x, size);
      final alpha = math.sin(phase * math.pi) * 0.85;
      final color = allDone && x > lastStart ? complete : primary;
      final radius = 1.4 + 1.4 * (1 - phase);
      canvas.drawCircle(Offset(x, y), radius + 2, Paint()..color = color.withValues(alpha: alpha * 0.18));
      canvas.drawCircle(Offset(x, y), radius, Paint()..color = color.withValues(alpha: alpha));
    }
  }

  Path _segment(int i, Size size, double cy) {
    final x0 = _x(i, size);
    final x1 = _x(i + 1, size);
    final h0 = _half(i);
    final h1 = _half(i + 1);
    final mid = (x0 + x1) / 2;
    return Path()
      ..moveTo(x0, cy - h0)
      ..cubicTo(mid, cy - h0, mid, cy - h1, x1, cy - h1)
      ..lineTo(x1, cy + h1)
      ..cubicTo(mid, cy + h1, mid, cy + h0, x0, cy + h0)
      ..close();
  }

  /// Labels never wider than the gap between two nodes, so neighbours don't overlap.
  double _labelWidth(Size size) {
    final gap = (size.width - 2 * _pad) / (steps.length - 1) - 4;
    return gap < 84 ? gap : 84;
  }

  void _label(Canvas canvas, Size size, String text, Offset center, Color color, bool bold) {
    final tp = TextPainter(
      text: TextSpan(text: text, style: labelStyle.copyWith(color: color, fontWeight: bold ? FontWeight.w700 : null)),
      textDirection: TextDirection.ltr,
      maxLines: 1,
      ellipsis: '…',
    )..layout(maxWidth: _labelWidth(size));
    var left = center.dx - tp.width / 2;
    if (left + tp.width > size.width) left = size.width - tp.width;
    if (left < 0) left = 0;
    tp.paint(canvas, Offset(left, center.dy));
  }

  @override
  void paint(Canvas canvas, Size size) {
    if (steps.length < 2) return;
    final cy = _bandHeight / 2;
    final reached = _reached();
    final allDone = reached == steps.length - 1;
    final start = _x(0, size);
    final fillX = reached < 0 ? start : start + (_x(reached, size) - start) * grow.value;
    for (var i = 0; i < steps.length - 1; i++) {
      canvas.drawPath(_segment(i, size, cy), Paint()..color = track.withValues(alpha: 0.35));
    }
    canvas.save();
    canvas.clipRect(Rect.fromLTRB(0, 0, fillX, _bandHeight));
    for (var i = 0; i < reached; i++) {
      var color = primary.withValues(alpha: 0.22);
      if (allDone && i == steps.length - 2) color = complete.withValues(alpha: 0.3);
      canvas.drawPath(_segment(i, size, cy), Paint()..color = color);
    }
    canvas.restore();
    _particles(canvas, size, cy, reached, fillX, allDone);
    for (var i = 0; i < steps.length; i++) {
      final step = steps[i];
      final x = _x(i, size);
      // A step lights up only when the filling band reaches it.
      final lit = step.done && (i == 0 || i > reached || x <= fillX + 0.5);
      var color = lit ? primary : track;
      if (allDone && lit && i == steps.length - 1) color = complete;
      final isNext = i == reached + 1;
      if (i == 0) {
        final h = _half(0) + 4;
        canvas.drawRRect(
          RRect.fromRectAndRadius(Rect.fromCenter(center: Offset(x, cy), width: 12, height: h * 2), const Radius.circular(6)),
          Paint()..color = color,
        );
      } else if (step.done || isNext) {
        final r = _half(i) + 3;
        canvas.drawRRect(
          RRect.fromRectAndRadius(
              Rect.fromCenter(center: Offset(x, cy), width: 12, height: r * 2 < 12 ? 12 : r * 2), const Radius.circular(6)),
          Paint()..color = lit ? color : track,
        );
      } else {
        canvas.drawRRect(
          RRect.fromRectAndRadius(Rect.fromCenter(center: Offset(x, cy), width: 14, height: 7), const Radius.circular(4)),
          Paint()..color = track,
        );
      }
      if (isNext && i > 0) {
        final pulse = (math.sin(flow.value * 2 * math.pi * 2) + 1) / 2;
        canvas.drawCircle(Offset(x, cy), 10 + 5 * pulse, Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = 2
          ..color = primary.withValues(alpha: 0.6 - 0.4 * pulse));
      }
      Color labelColor = mutedColor;
      if (lit) labelColor = primary;
      if (allDone && lit && i == steps.length - 1) labelColor = complete;
      _label(canvas, size, step.label, Offset(x, _bandHeight + 8), labelColor, lit);
    }
  }

  @override
  bool shouldRepaint(_FunnelPainter old) => old.steps != steps || old.primary != primary || old.grow != grow;
}
