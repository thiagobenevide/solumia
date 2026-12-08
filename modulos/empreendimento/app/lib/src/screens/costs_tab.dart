import 'package:agent_core/agent_core.dart';
import 'package:flutter/material.dart';

import '../api_esteira.dart';
import '../models.dart';
import '../ui/solumia.dart';
import 'util.dart';

/// Claude usage (escalation), in the look of reference screen 7: status cards, cost per day with the
/// average line, cost per channel and per reason, and the calls as a table (tap a row to read the answer).
class CostsTab extends StatelessWidget {
  const CostsTab({super.key, required this.api});

  final ApiEsteira api;

  @override
  Widget build(BuildContext context) => Sondagem<Json>(
    intervalo: const Duration(seconds: 15),
    carregar: api.costs,
    construir: (context, d, _) {
      final regs = <Json>[];
      for (final r in d['registros'] as List) {
        regs.add(r as Json);
      }
      final byEp = <Json>[];
      for (final p in d['por_episodio'] as List) {
        byEp.add(p as Json);
      }
      return ListView(
        padding: sPagePadding(context),
        children: [
          _StatusCards(d: d),
          const SizedBox(height: 24),
          LayoutBuilder(
            builder: (context, box) {
              final local = d['local'] as Json?;
              final daily = SCard(child: local == null ? _DailyCost(regs: regs) : _StackedDaily(local: local));
              final split = SCard(child: _Split(byEp: byEp, regs: regs, local: local));
              if (box.maxWidth < 900) return Column(children: [daily, const SizedBox(height: 16), split]);
              return Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Expanded(flex: 6, child: daily),
                  const SizedBox(width: 16),
                  Expanded(flex: 4, child: split),
                ],
              );
            },
          ),
          const SizedBox(height: 24),
          SCard(padding: EdgeInsets.zero, child: _CallsTable(regs: regs)),
          const SizedBox(height: 12),
          Text(
            'O Claude só é chamado quando o código e o LLM local não resolvem com confiança. As chamadas usam a sua '
            'assinatura (sem chave de API); os valores em US\$ são o equivalente em preço de API, só para medir o '
            'consumo e aplicar os tetos.',
            style: SText.bodySm,
          ),
        ],
      );
    },
  );
}

class _StatusCards extends StatelessWidget {
  const _StatusCards({required this.d});

  final Json d;

  @override
  Widget build(BuildContext context) {
    final today = (d['hoje'] as num?) ?? 0;
    final cap = (d['teto_dia_usd'] as num?) ?? 0;
    final used = cap <= 0 ? 0 : (today / cap * 100).round();
    final cards = [
      MetricCard(label: 'Custo total Claude', value: dollars(d['total'] as num?, places: 2), detail: '${d['modelo']}'),
      MetricCard(label: 'Hoje', value: dollars(today, places: 2), detail: 'o resto roda na LLM local'),
      MetricCard(
        label: 'Teto do dia',
        value: '$used%',
        detail: 'de ${dollars(cap, places: 2)} • por episódio ${dollars(d['teto_episodio_usd'] as num?, places: 2)}',
        color: used >= 80 ? SColors.amber : SColors.text,
      ),
      MetricCard(label: 'Chamadas', value: '${d['n_registros']}', detail: 'escalonamentos ao Claude'),
      ..._localCards(d['local'] as Json?),
    ];
    return LayoutBuilder(
      builder: (context, box) {
        final columns = box.maxWidth >= 900 ? (cards.length > 4 ? 3 : 4) : 2;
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

/// Local LLM cards: share of local calls and the estimated energy of the GPU while it answers.
List<Widget> _localCards(Json? local) {
  if (local == null) return const [];
  final hours = ((local['segundos'] as num?) ?? 0) / 3600;
  return [
    MetricCard(
      label: 'Chamadas na LLM local',
      value: '${local['pct_local']}%',
      detail: '${local['chamadas']} locais • ${local['chamadas_claude']} no Claude',
      color: SColors.success,
    ),
    MetricCard(
      label: 'Energia da LLM local (estimativa)',
      value: reais(local['energia_brl'] as num?),
      detail:
          '${hours.toStringAsFixed(1)} h de GPU × ${local['watts']} W × ${reais(local['tarifa_kwh'] as num?)}/kWh • '
          '${local['tokens']} tokens',
    ),
  ];
}

String reais(num? value) => 'R\$ ${(value ?? 0).toStringAsFixed(2).replaceFirst('.', ',')}';

/// Cost per day of the last 30 days in R\$, stacked: local LLM energy (estimate) under the Claude cost
/// converted at `cotacao_usd`; dashed line = daily average of the sum.
class _StackedDaily extends StatelessWidget {
  const _StackedDaily({required this.local});

  final Json local;

  @override
  Widget build(BuildContext context) {
    final days = <Json>[];
    for (final day in local['por_dia'] as List? ?? const []) {
      days.add(day as Json);
    }
    final localValues = <double>[];
    final claudeValues = <double>[];
    var sum = 0.0;
    for (final day in days) {
      final l = ((day['local_brl'] as num?) ?? 0).toDouble();
      final c = ((day['claude_brl'] as num?) ?? 0).toDouble();
      localValues.add(l);
      claudeValues.add(c);
      sum += l + c;
    }
    final average = days.isEmpty ? 0.0 : sum / days.length;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SectionLabel('Custo por dia (R\$)', trailing: Text('média diária: ${reais(average)}', style: SText.monoSm)),
        Wrap(
          spacing: 16,
          runSpacing: 4,
          children: [
            const _Legend(color: SColors.success, text: 'LLM local (energia, estimativa)'),
            _Legend(color: SColors.amber, text: 'Claude (US\$ × ${local['cotacao_usd']})'),
          ],
        ),
        const SizedBox(height: 8),
        SizedBox(
          height: 180,
          child: days.isEmpty
              ? Center(child: Text('Nenhuma chamada.', style: SText.bodySm))
              : CustomPaint(
                  size: Size.infinite,
                  painter: _StackPainter(bottom: localValues, top: claudeValues, average: average),
                ),
        ),
        if (days.isNotEmpty) ...[
          const SizedBox(height: 6),
          Row(
            children: [
              Text(_short('${days.first['dia']}'), style: SText.monoSm),
              const Spacer(),
              Text(_short('${days.last['dia']}'), style: SText.monoSm),
            ],
          ),
        ],
      ],
    );
  }

  static String _short(String day) => day.length >= 10 ? day.substring(5).replaceFirst('-', '/') : day;
}

class _Legend extends StatelessWidget {
  const _Legend({required this.color, required this.text});

  final Color color;
  final String text;

  @override
  Widget build(BuildContext context) => Row(
    mainAxisSize: MainAxisSize.min,
    children: [
      Container(width: 10, height: 10, decoration: BoxDecoration(color: color, borderRadius: BorderRadius.circular(2))),
      const SizedBox(width: 6),
      Text(text, style: SText.bodySm),
    ],
  );
}

class _StackPainter extends CustomPainter {
  _StackPainter({required this.bottom, required this.top, required this.average});

  final List<double> bottom;
  final List<double> top;
  final double average;

  @override
  void paint(Canvas canvas, Size size) {
    var highest = average;
    for (var i = 0; i < bottom.length; i++) {
      if (bottom[i] + top[i] > highest) highest = bottom[i] + top[i];
    }
    if (highest <= 0) highest = 1;
    final usable = size.height - 8;
    final slot = size.width / bottom.length;
    final localPaint = Paint()..color = SColors.success;
    final claudePaint = Paint()..color = SColors.amber;
    for (var i = 0; i < bottom.length; i++) {
      final x = i * slot + slot * 0.2;
      final low = bottom[i] / highest * usable;
      final high = top[i] / highest * usable;
      canvas.drawRect(Rect.fromLTWH(x, size.height - low, slot * 0.6, low), localPaint);
      canvas.drawRect(Rect.fromLTWH(x, size.height - low - high, slot * 0.6, high), claudePaint);
    }
    final y = size.height - average / highest * usable;
    final dash = Paint()
      ..color = SColors.textSecondary
      ..strokeWidth = 1;
    for (var x = 0.0; x < size.width; x += 8) {
      canvas.drawLine(Offset(x, y), Offset(x + 4, y), dash);
    }
  }

  @override
  bool shouldRepaint(_StackPainter oldDelegate) =>
      oldDelegate.bottom != bottom || oldDelegate.top != top || oldDelegate.average != average;
}

/// Cost summed per day (`registros[].t`), last 30 days with calls.
class _DailyCost extends StatelessWidget {
  const _DailyCost({required this.regs});

  final List<Json> regs;

  @override
  Widget build(BuildContext context) {
    final perDay = <String, double>{};
    for (final r in regs) {
      final day = '${r['t']}'.length >= 10 ? '${r['t']}'.substring(0, 10) : '?';
      perDay[day] = (perDay[day] ?? 0) + ((r['cost'] as num?) ?? 0).toDouble();
    }
    final days = perDay.keys.toList()..sort();
    final last = days.length > 30 ? days.sublist(days.length - 30) : days;
    final values = <double>[];
    for (final day in last) {
      values.add(perDay[day]!);
    }
    var sum = 0.0;
    for (final v in values) {
      sum += v;
    }
    final average = values.isEmpty ? 0.0 : sum / values.length;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SectionLabel('Custo por dia', trailing: Text('média diária: ${dollars(average, places: 2)}', style: SText.monoSm)),
        SizedBox(
          height: 180,
          child: values.isEmpty
              ? Center(child: Text('Nenhuma chamada.', style: SText.bodySm))
              : CustomPaint(size: Size.infinite, painter: _BarsPainter(values: values, average: average)),
        ),
        if (last.isNotEmpty) ...[
          const SizedBox(height: 6),
          Row(
            children: [
              Text(last.first.substring(5).replaceFirst('-', '/'), style: SText.monoSm),
              const Spacer(),
              Text(last.last.substring(5).replaceFirst('-', '/'), style: SText.monoSm),
            ],
          ),
        ],
      ],
    );
  }
}

class _BarsPainter extends CustomPainter {
  _BarsPainter({required this.values, required this.average});

  final List<double> values;
  final double average;

  @override
  void paint(Canvas canvas, Size size) {
    var top = average;
    for (final v in values) {
      if (v > top) top = v;
    }
    if (top <= 0) top = 1;
    final slot = size.width / values.length;
    final bar = Paint()..color = SColors.primary;
    for (var i = 0; i < values.length; i++) {
      final height = values[i] / top * (size.height - 8);
      final rect = Rect.fromLTWH(i * slot + slot * 0.2, size.height - height, slot * 0.6, height);
      canvas.drawRRect(RRect.fromRectAndRadius(rect, const Radius.circular(2)), bar);
    }
    final y = size.height - average / top * (size.height - 8);
    final dash = Paint()
      ..color = SColors.amber
      ..strokeWidth = 1;
    for (var x = 0.0; x < size.width; x += 8) {
      canvas.drawLine(Offset(x, y), Offset(x + 4, y), dash);
    }
  }

  @override
  bool shouldRepaint(_BarsPainter oldDelegate) => oldDelegate.values != values || oldDelegate.average != average;
}

/// Cost per channel (episode prefix before '-') and per reason of the call.
class _Split extends StatelessWidget {
  const _Split({required this.byEp, required this.regs, this.local});

  final List<Json> byEp;
  final List<Json> regs;

  /// With the local block, the stages add local energy and Claude in R\$.
  final Json? local;

  @override
  Widget build(BuildContext context) {
    final perChannel = <String, double>{};
    for (final p in byEp) {
      final channel = '${p['ep']}'.split('-').first;
      perChannel[channel] = (perChannel[channel] ?? 0) + ((p['custo'] as num?) ?? 0).toDouble();
    }
    final perReason = <String, double>{};
    for (final r in regs) {
      final reason = '${r['reason'] ?? '?'}';
      perReason[reason] = (perReason[reason] ?? 0) + ((r['cost'] as num?) ?? 0).toDouble();
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const SectionLabel('Custo por canal'),
        ..._bars(perChannel),
        const SizedBox(height: 16),
        SectionLabel(local == null ? 'Custo por etapa' : 'Custo por etapa (R\$, local + Claude)'),
        if (local == null) ..._bars(perReason, limit: 6) else ..._stageBars(local!),
      ],
    );
  }

  /// Stage = local LLM operation or Claude reason; the bar shows the local share in green.
  List<Widget> _stageBars(Json local) {
    final stages = <Json>[];
    for (final s in local['por_etapa'] as List? ?? const []) {
      stages.add(s as Json);
    }
    final shown = stages.length > 6 ? stages.sublist(0, 6) : stages;
    var top = 0.0;
    for (final s in shown) {
      final total = ((s['local_brl'] as num?) ?? 0) + ((s['claude_brl'] as num?) ?? 0);
      if (total > top) top = total.toDouble();
    }
    if (top <= 0) top = 1;
    final rows = <Widget>[];
    if (shown.isEmpty) rows.add(Text('—', style: SText.bodySm));
    for (final s in shown) {
      final localBrl = ((s['local_brl'] as num?) ?? 0).toDouble();
      final claudeBrl = ((s['claude_brl'] as num?) ?? 0).toDouble();
      rows.add(
        Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text('${s['etapa']}', style: SText.bodySm.copyWith(color: SColors.text), overflow: TextOverflow.ellipsis),
                  ),
                  Text('${reais(localBrl + claudeBrl)} • ${s['calls']} locais', style: SText.monoSm),
                ],
              ),
              const SizedBox(height: 4),
              ClipRRect(
                borderRadius: BorderRadius.circular(999),
                child: SizedBox(
                  height: 4,
                  child: Row(children: _segments(localBrl / top, claudeBrl / top)),
                ),
              ),
            ],
          ),
        ),
      );
    }
    return rows;
  }

  /// Bar split in local (green), Claude (amber) and the rest (empty); zero-width parts are left out.
  static List<Widget> _segments(double localShare, double claudeShare) {
    final parts = [
      (localShare, SColors.success),
      (claudeShare, SColors.amber),
      (1 - localShare - claudeShare, SColors.border),
    ];
    final out = <Widget>[];
    for (final (share, color) in parts) {
      final flex = (share * 1000).round();
      if (flex > 0) out.add(Expanded(flex: flex, child: ColoredBox(color: color)));
    }
    return out;
  }

  List<Widget> _bars(Map<String, double> data, {int limit = 8}) {
    final entries = data.entries.toList()..sort((a, b) => b.value.compareTo(a.value));
    final shown = entries.length > limit ? entries.sublist(0, limit) : entries;
    final top = shown.isEmpty || shown.first.value <= 0 ? 1.0 : shown.first.value;
    final rows = <Widget>[];
    if (shown.isEmpty) rows.add(Text('—', style: SText.bodySm));
    for (final e in shown) {
      rows.add(
        Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(e.key, style: SText.bodySm.copyWith(color: SColors.text), overflow: TextOverflow.ellipsis),
                  ),
                  Text(dollars(e.value, places: 2), style: SText.monoSm),
                ],
              ),
              const SizedBox(height: 4),
              ClipRRect(
                borderRadius: BorderRadius.circular(999),
                child: LinearProgressIndicator(
                  value: e.value / top,
                  minHeight: 4,
                  backgroundColor: SColors.border,
                  color: SColors.primary,
                ),
              ),
            ],
          ),
        ),
      );
    }
    return rows;
  }
}

/// The calls as a table: status pill, reason, channel, episode, date, cost; tap to read the answer.
class _CallsTable extends StatelessWidget {
  const _CallsTable({required this.regs});

  final List<Json> regs;

  @override
  Widget build(BuildContext context) {
    final rows = <DataRow>[];
    for (final r in regs) {
      final t = '${r['t']}';
      final when = t.length >= 16 ? t.substring(5, 16).replaceFirst('T', ' ') : t;
      final answered = r['answer'] != null;
      rows.add(
        DataRow(
          onSelectChanged: answered ? (_) => _show(context, r) : null,
          cells: [
            DataCell(StatusPillS(answered ? 'Concluído' : 'Sem resposta', answered ? SColors.success : SColors.amber)),
            DataCell(Text('${r['reason']}', style: SText.labelLg)),
            DataCell(Text('${r['ep']}'.split('-').first, style: SText.bodySm)),
            DataCell(Text('${r['ep']}', style: SText.monoSm)),
            DataCell(Text(when, style: SText.monoSm)),
            DataCell(Text(dollars((r['cost'] as num?) ?? 0, places: 4), style: SText.monoSm)),
          ],
        ),
      );
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Padding(padding: const EdgeInsets.fromLTRB(16, 16, 16, 0), child: Text('Chamadas', style: SText.titleMd)),
        if (rows.isEmpty) Padding(padding: const EdgeInsets.all(16), child: Text('Nenhuma chamada.', style: SText.bodySm)),
        if (rows.isNotEmpty)
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: DataTable(
              showCheckboxColumn: false,
              headingTextStyle: SText.labelSm,
              columns: const [
                DataColumn(label: Text('STATUS')),
                DataColumn(label: Text('ETAPA')),
                DataColumn(label: Text('CANAL')),
                DataColumn(label: Text('EPISÓDIO')),
                DataColumn(label: Text('DATA')),
                DataColumn(label: Text('CUSTO'), numeric: true),
              ],
              rows: rows,
            ),
          ),
      ],
    );
  }

  void _show(BuildContext context, Json r) => showDialog<void>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: Text('${r['reason']} • ${r['ep']}'),
      content: SizedBox(
        width: 640,
        child: SingleChildScrollView(child: SelectableText('${r['answer']}', style: SText.monoSm.copyWith(color: SColors.text))),
      ),
      actions: [TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Fechar'))],
    ),
  );
}

/// Colored status pill of the tables (Rodando, Concluído, Falhou…).
class StatusPillS extends StatelessWidget {
  const StatusPillS(this.text, this.color, {super.key});

  final String text;
  final Color color;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
    decoration: BoxDecoration(
      color: color.withValues(alpha: 0.12),
      borderRadius: BorderRadius.circular(999),
      border: Border.all(color: color.withValues(alpha: 0.5)),
    ),
    child: Text(text, style: SText.monoSm.copyWith(color: color)),
  );
}
