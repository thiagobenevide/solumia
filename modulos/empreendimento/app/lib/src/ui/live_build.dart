import 'package:flutter/material.dart';

import '../models.dart' show Json;
import 'partial_json.dart';
import 'solumia.dart';

/// One process building something right now (`GET /api/v1/scene3d/live?node=`): node, step and the LLM call
/// whose answer arrives token by token.
class LiveBuild {
  LiveBuild.fromJson(Json j)
    : pid = (j['pid'] as num?)?.toInt() ?? 0,
      node = j['node'] as String? ?? '',
      detail = j['detail'] as String? ?? '',
      since = _time(j['since']),
      progress = j['progress'] as Json?,
      call = j['call'] == null ? null : LiveCall.fromJson(j['call'] as Json);

  final int pid;
  final String node;
  final String detail;
  final DateTime? since;
  final Json? progress;
  final LiveCall? call;
}

class LiveCall {
  LiveCall.fromJson(Json j)
    : name = j['name'] as String? ?? '',
      model = j['model'] as String? ?? '',
      engine = j['engine'] as String? ?? '',
      schema = j['schema'] as String? ?? '',
      partial = j['partial'] as String? ?? '',
      tokens = (j['tokens'] as num?)?.toInt() ?? 0,
      start = _time(j['start']);

  final String name;
  final String model;
  final String engine;

  /// Pydantic model of the answer (`Storyboard`, `ShotPlan`, `Check`, `PieceLocal`…): says how to draw it.
  final String schema;
  final String partial;
  final int tokens;
  final DateTime? start;

  /// The answer parsed so far (closed by [parsePartialJson]); null while nothing is readable.
  Object? get parsed => parsePartialJson(partial);

  double get tokensPerSecond {
    final began = start;
    if (began == null) return 0;
    final seconds = DateTime.now().difference(began).inMilliseconds / 1000;
    return seconds <= 0 ? 0 : tokens / seconds;
  }
}

DateTime? _time(Object? seconds) =>
    seconds is num ? DateTime.fromMillisecondsSinceEpoch((seconds * 1000).round()) : null;

/// Pulsing dot + "Construindo ao vivo" + engine, model, tokens and speed: the head of every live panel.
class LiveHeader extends StatelessWidget {
  const LiveHeader({super.key, required this.live, required this.title});

  final LiveBuild live;
  final String title;

  @override
  Widget build(BuildContext context) {
    final call = live.call;
    final chips = <Widget>[];
    if (call != null) {
      chips.add(_Tag(call.engine == 'claude' ? 'Claude' : 'LLM local', SColors.amber));
      if (call.model.isNotEmpty) chips.add(_Tag(call.model, SColors.textSecondary));
      chips.add(
        _Tag('${call.tokens} tokens • ${call.tokensPerSecond.toStringAsFixed(0)} tok/s', SColors.textSecondary),
      );
    }
    final head = Row(
      children: [
        const PulseDot(color: SColors.amber),
        const SizedBox(width: 8),
        Flexible(child: Text(title, style: SText.titleMd, maxLines: 1, overflow: TextOverflow.ellipsis)),
        const SizedBox(width: 10),
        Flexible(
          child: Text(live.detail, maxLines: 1, overflow: TextOverflow.ellipsis, style: SText.monoSm),
        ),
      ],
    );
    // narrow: the engine/model/speed chips go to a second line instead of squeezing the title
    if (isPhone(context)) {
      return Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        spacing: 6,
        children: [head, Wrap(spacing: 6, runSpacing: 6, children: chips)],
      );
    }
    return Row(
      children: [
        Expanded(child: head),
        const SizedBox(width: 10),
        Wrap(spacing: 6, children: chips),
      ],
    );
  }
}

class _Tag extends StatelessWidget {
  const _Tag(this.text, this.color);

  final String text;
  final Color color;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
    decoration: BoxDecoration(
      borderRadius: BorderRadius.circular(999),
      border: Border.all(color: color.withValues(alpha: 0.5)),
    ),
    child: Text(text, style: SText.monoSm.copyWith(color: color)),
  );
}

/// Dot that breathes while something is being generated.
class PulseDot extends StatefulWidget {
  const PulseDot({super.key, required this.color, this.size = 10});

  final Color color;
  final double size;

  @override
  State<PulseDot> createState() => _PulseDotState();
}

class _PulseDotState extends State<PulseDot> with SingleTickerProviderStateMixin {
  late final AnimationController _pulse = AnimationController(vsync: this, duration: const Duration(milliseconds: 1200))
    ..repeat(reverse: true);

  @override
  void dispose() {
    _pulse.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => FadeTransition(
    opacity: Tween<double>(begin: 0.35, end: 1).animate(_pulse),
    child: Container(
      width: widget.size,
      height: widget.size,
      decoration: BoxDecoration(
        color: widget.color,
        shape: BoxShape.circle,
        boxShadow: [BoxShadow(color: widget.color.withValues(alpha: 0.5), blurRadius: 6)],
      ),
    ),
  );
}

/// Text being written: the last characters typed plus a blinking cursor while [typing].
class TypingText extends StatefulWidget {
  const TypingText(this.text, {super.key, this.typing = true, this.style, this.maxLines});

  final String text;
  final bool typing;
  final TextStyle? style;
  final int? maxLines;

  @override
  State<TypingText> createState() => _TypingTextState();
}

class _TypingTextState extends State<TypingText> with SingleTickerProviderStateMixin {
  late final AnimationController _blink = AnimationController(vsync: this, duration: const Duration(milliseconds: 530))
    ..repeat(reverse: true);

  @override
  void dispose() {
    _blink.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final style = widget.style ?? SText.labelLg;
    if (!widget.typing) {
      return Text(widget.text, style: style, maxLines: widget.maxLines, overflow: TextOverflow.ellipsis);
    }
    return AnimatedBuilder(
      animation: _blink,
      builder: (context, _) => Text.rich(
        TextSpan(
          children: [
            TextSpan(text: widget.text),
            TextSpan(
              text: '▍',
              style: TextStyle(color: SColors.amber.withValues(alpha: _blink.value)),
            ),
          ],
        ),
        style: style,
        maxLines: widget.maxLines,
        overflow: TextOverflow.ellipsis,
      ),
    );
  }
}

/// Code arriving: the tail of [code] in mono, newest line at the bottom, cursor at the end.
class LiveCode extends StatelessWidget {
  const LiveCode({super.key, required this.code, required this.label, this.typing = true, this.lines = 14});

  final String code;
  final String label;
  final bool typing;
  final int lines;

  @override
  Widget build(BuildContext context) {
    final all = code.split('\n');
    final tail = all.length > lines ? all.sublist(all.length - lines) : all;
    final first = all.length - tail.length + 1;
    final rows = <Widget>[];
    for (var i = 0; i < tail.length; i++) {
      final last = i == tail.length - 1;
      rows.add(
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SizedBox(
              width: 34,
              child: Text(
                '${first + i}',
                textAlign: TextAlign.right,
                style: SText.monoSm.copyWith(color: SColors.textDisabled),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: TypingText(
                tail[i],
                typing: typing && last,
                style: SText.monoSm.copyWith(color: last ? SColors.text : SColors.textSecondary),
                maxLines: 1,
              ),
            ),
          ],
        ),
      );
    }
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: SColors.recessed,
        borderRadius: sControlRadius,
        border: Border.all(color: SColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: SText.labelSm),
          const SizedBox(height: 8),
          ...rows,
        ],
      ),
    );
  }
}

/// Any answer as a tree that grows: every key that arrives appears, the last one written glows amber.
class JsonGrowView extends StatelessWidget {
  const JsonGrowView({super.key, required this.value, this.typing = true});

  final Object? value;
  final bool typing;

  @override
  Widget build(BuildContext context) {
    final rows = <Widget>[];
    _rows(value, 0, rows, true);
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: rows);
  }

  void _rows(Object? node, int depth, List<Widget> rows, bool lastPath) {
    if (node is Map) {
      final keys = node.keys.toList();
      for (var i = 0; i < keys.length; i++) {
        final last = lastPath && i == keys.length - 1;
        _entry('${keys[i]}', node[keys[i]], depth, rows, last);
      }
    } else if (node is List) {
      for (var i = 0; i < node.length; i++) {
        final last = lastPath && i == node.length - 1;
        _entry('[$i]', node[i], depth, rows, last);
      }
    }
  }

  void _entry(String key, Object? child, int depth, List<Widget> rows, bool last) {
    final leaf = child is! Map && child is! List;
    final color = last ? SColors.amber : SColors.textSecondary;
    rows.add(
      Padding(
        padding: EdgeInsets.only(left: depth * 14.0, top: 2),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('$key: ', style: SText.monoSm.copyWith(color: color)),
            if (leaf)
              Expanded(
                child: TypingText(
                  '$child',
                  typing: typing && last,
                  maxLines: 2,
                  style: SText.monoSm.copyWith(color: SColors.text),
                ),
              ),
          ],
        ),
      ),
    );
    if (!leaf) _rows(child, depth + 1, rows, last);
  }
}
