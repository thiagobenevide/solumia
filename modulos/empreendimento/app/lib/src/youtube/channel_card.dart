import 'package:flutter/material.dart';

import '../models.dart';
import '../ui/solumia.dart';
import 'youtube_api.dart' show Doc;

/// What the hub knows about one channel beyond the vault note: its Studio style (palette, version, formats)
/// and the episodes of the esteira. Empty when the esteira is offline.
class ChannelProduction {
  const ChannelProduction({this.style, this.episodes = const []});

  /// Entry of `GET /api/v1/estudio/canais` for the channel (`estilos`, `episodios`).
  final Json? style;
  final List<EpisodeSummary> episodes;

  Json? get mainStyle {
    final styles = style?['estilos'] as List? ?? const [];
    return styles.isEmpty ? null : styles.first as Json;
  }

  int get inProduction {
    var count = 0;
    for (final e in episodes) {
      if (!e.prog.finalReady) count++;
    }
    return count;
  }

  int get ready {
    var count = 0;
    for (final e in episodes) {
      if (e.prog.finalReady) count++;
    }
    return count;
  }

  /// The next delivery among the videos still in production: the earliest deadline or, when none has a
  /// deadline, the one closest to the end.
  EpisodeSummary? get next {
    EpisodeSummary? best;
    for (final e in episodes) {
      if (e.prog.finalReady) continue;
      if (best == null || compareByDeadline(e, best) < 0) best = e;
    }
    return best;
  }
}

/// Earliest deadline first, videos without a deadline last; ties by progress (most advanced first).
int compareByDeadline(EpisodeSummary a, EpisodeSummary b) {
  final da = a.prazo;
  final db = b.prazo;
  if (da != null && db != null && da != db) return da.compareTo(db);
  if (da != null && db == null) return -1;
  if (da == null && db != null) return 1;
  return b.prog.fraction.compareTo(a.prog.fraction);
}

Color? hexColor(Object? value) {
  final text = '${value ?? ''}'.replaceFirst('#', '');
  if (text.length != 6) return null;
  final parsed = int.tryParse(text, radix: 16);
  return parsed == null ? null : Color(0xFF000000 | parsed);
}

bool isActive(Doc channel) => channel['status'] == 'ativo';

/// Channel card of the hub (reference screen 1): abstract cover in the channel's palette with the formats,
/// avatar, name, niche, status with the style version, counts of the vault collections, next delivery
/// and the two ways in (style studio, channel).
class ChannelCard extends StatefulWidget {
  const ChannelCard({
    super.key,
    required this.channel,
    required this.schema,
    required this.production,
    required this.onOpen,
    this.onStudio,
  });

  final Doc channel;
  final Doc schema;
  final ChannelProduction production;
  final VoidCallback onOpen;
  final VoidCallback? onStudio;

  @override
  State<ChannelCard> createState() => _ChannelCardState();
}

class _ChannelCardState extends State<ChannelCard> {
  bool _hover = false;

  @override
  Widget build(BuildContext context) {
    final channel = widget.channel;
    final style = widget.production.mainStyle;
    final accent = hexColor(style?['destaque']) ?? SColors.primary;
    final background = hexColor(style?['fundo']) ?? SColors.recessed;
    final name = '${channel['nome'] ?? channel['slug']}';
    final formats = <String>[];
    for (final f in style?['formatos'] as List? ?? const ['16:9']) {
      formats.add('$f');
    }
    return MouseRegion(
      onEnter: (_) => setState(() => _hover = true),
      onExit: (_) => setState(() => _hover = false),
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 120),
        decoration: BoxDecoration(
          color: _hover ? SColors.hover : SColors.surface,
          borderRadius: sCardRadius,
          border: Border.all(color: _hover ? SColors.borderStrong : SColors.border),
        ),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: widget.onOpen,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              _Cover(accent: accent, background: background, formats: formats, seed: name.hashCode),
              Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        _Avatar(letter: name.isEmpty ? '?' : name[0].toUpperCase(), color: accent),
                        const SizedBox(width: 10),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(name, style: SText.titleMd, maxLines: 1, overflow: TextOverflow.ellipsis),
                              Text(
                                '${channel['titulo'] ?? ''}',
                                style: SText.bodySm,
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                              ),
                            ],
                          ),
                        ),
                        _StatusPill(channel: channel, version: style?['versao']),
                      ],
                    ),
                    const SizedBox(height: 12),
                    Text(_counts(), style: SText.monoSm, maxLines: 1, overflow: TextOverflow.ellipsis),
                    const SizedBox(height: 6),
                    _NextDelivery(production: widget.production, active: isActive(channel)),
                    const SizedBox(height: 12),
                    Wrap(
                      alignment: WrapAlignment.spaceBetween,
                      children: [
                        if (widget.onStudio != null)
                          TextButton(onPressed: widget.onStudio, child: const Text('Estúdio de Estilo')),
                        TextButton(onPressed: widget.onOpen, child: const Text('Entrar no canal →')),
                      ],
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  /// "3 temas • 49 roteiros • 7 episódios": totals of the vault collections plus the esteira episodes.
  String _counts() {
    final collections = widget.channel['colecoes'] as Doc? ?? const {};
    final parts = <String>[];
    for (final col in widget.schema['colecoes'] as List? ?? const []) {
      final data = collections[col['id']] as Doc?;
      final total = data?['total'] ?? 0;
      if (total == 0) continue;
      parts.add('$total ${'${col['nome']}'.toLowerCase()}');
    }
    final episodes = widget.production.episodes.length;
    if (episodes > 0) parts.add('$episodes episódios');
    return parts.isEmpty ? 'nada no cofre ainda' : parts.join(' • ');
  }
}

class _Avatar extends StatelessWidget {
  const _Avatar({required this.letter, required this.color});

  final String letter;
  final Color color;

  @override
  Widget build(BuildContext context) => Container(
    width: 32,
    height: 32,
    alignment: Alignment.center,
    decoration: BoxDecoration(
      color: color.withValues(alpha: 0.18),
      borderRadius: sControlRadius,
      border: Border.all(color: color.withValues(alpha: 0.6)),
    ),
    child: Text(letter, style: SText.titleMd.copyWith(color: color, fontFamily: SText.display)),
  );
}

class _StatusPill extends StatelessWidget {
  const _StatusPill({required this.channel, required this.version});

  final Doc channel;
  final Object? version;

  @override
  Widget build(BuildContext context) {
    final active = isActive(channel);
    final color = active ? SColors.success : SColors.amber;
    final label = active ? 'Ativo' : '${channel['status'] ?? 'config'}';
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: color.withValues(alpha: 0.5)),
      ),
      child: Text('$label • v${version ?? 0}', style: SText.monoSm.copyWith(color: color)),
    );
  }
}

class _NextDelivery extends StatelessWidget {
  const _NextDelivery({required this.production, required this.active});

  final ChannelProduction production;
  final bool active;

  @override
  Widget build(BuildContext context) {
    final next = production.next;
    if (next == null) {
      final text = production.mainStyle == null ? 'Defina o estilo para começar a produzir' : 'Nenhum vídeo em produção';
      return Text(text, style: SText.bodySm.copyWith(color: active ? SColors.textSecondary : SColors.amber));
    }
    final stage = next.prog.rodando ?? '${next.prog.doneSteps}/${next.prog.total} etapas';
    final deadline = next.prazo;
    final late = daysLate(deadline);
    var when = stage;
    if (deadline != null) when = deadlineLabel(deadline);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          'Próxima entrega: Ep #${next.numero} • $when',
          style: SText.bodySm.copyWith(color: SColors.text),
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
        ),
        if (late > 0)
          Text(
            'Atrasado $late ${late == 1 ? 'dia' : 'dias'}',
            style: SText.bodySm.copyWith(color: SColors.danger, fontWeight: FontWeight.w600),
          ),
        const SizedBox(height: 6),
        ClipRRect(
          borderRadius: BorderRadius.circular(999),
          child: LinearProgressIndicator(
            value: next.prog.fraction,
            minHeight: 3,
            backgroundColor: SColors.border,
            color: next.prog.erro != null ? SColors.danger : SColors.primary,
          ),
        ),
      ],
    );
  }
}

/// Abstract geometric cover in the channel's palette (no stock photos): orbits and bars from a seed, so each
/// channel always gets the same composition. Format badges on top.
class _Cover extends StatelessWidget {
  const _Cover({required this.accent, required this.background, required this.formats, required this.seed});

  final Color accent;
  final Color background;
  final List<String> formats;
  final int seed;

  @override
  Widget build(BuildContext context) => SizedBox(
    height: 132,
    child: Stack(
      children: [
        Positioned.fill(
          child: CustomPaint(
            painter: _CoverPainter(accent: accent, background: background, seed: seed),
          ),
        ),
        Positioned(
          left: 10,
          top: 10,
          child: Row(
            children: [
              for (final f in formats)
                Container(
                  margin: const EdgeInsets.only(right: 4),
                  padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 1),
                  decoration: BoxDecoration(
                    color: Colors.black.withValues(alpha: 0.45),
                    borderRadius: BorderRadius.circular(4),
                  ),
                  child: Text(f, style: SText.monoSm.copyWith(color: Colors.white)),
                ),
            ],
          ),
        ),
      ],
    ),
  );
}

class _CoverPainter extends CustomPainter {
  _CoverPainter({required this.accent, required this.background, required this.seed});

  final Color accent;
  final Color background;
  final int seed;

  @override
  void paint(Canvas canvas, Size size) {
    canvas.drawRect(Offset.zero & size, Paint()..color = background);
    final center = Offset(size.width * (0.35 + (seed % 30) / 100), size.height * 0.5);
    final ring = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.2;
    for (var i = 0; i < 3; i++) {
      ring.color = accent.withValues(alpha: 0.55 - i * 0.15);
      final rect = Rect.fromCenter(center: center, width: 120.0 + i * 70, height: 36.0 + i * 22);
      canvas.drawOval(rect, ring);
    }
    canvas.drawCircle(center, 14, Paint()..color = accent);
    final bar = Paint()..color = accent.withValues(alpha: 0.35);
    final right = size.width - 24;
    for (var i = 0; i < 5; i++) {
      final height = 14.0 + ((seed >> i) & 7) * 8;
      canvas.drawRRect(
        RRect.fromRectAndRadius(
          Rect.fromLTWH(right - i * 12, size.height - 16 - height, 7, height),
          const Radius.circular(2),
        ),
        bar,
      );
    }
  }

  @override
  bool shouldRepaint(_CoverPainter oldDelegate) =>
      oldDelegate.accent != accent || oldDelegate.background != background || oldDelegate.seed != seed;
}
