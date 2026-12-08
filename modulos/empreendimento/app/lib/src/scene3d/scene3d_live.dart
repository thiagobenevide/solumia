import 'package:flutter/material.dart';

import '../models.dart' show Json;
import '../ui/live_build.dart';
import '../ui/solumia.dart';

/// Live stage of a 3D animation being planned: draws what the LLM has already decided in the answer that is
/// still arriving. `Storyboard` → cast entering the stage with color and texture + shot strip growing;
/// `ShotPlan` → the shot's camera, captions and actions; `Check` → the visual critic marking each still.
class Scene3dLiveStage extends StatelessWidget {
  const Scene3dLiveStage({super.key, required this.live});

  final LiveBuild live;

  @override
  Widget build(BuildContext context) {
    final call = live.call;
    final parsed = call?.parsed;
    Widget body;
    if (call == null) {
      body = _Waiting(detail: live.detail);
    } else if (parsed is Map && call.schema == 'Storyboard') {
      body = _StoryboardLive(data: parsed);
    } else if (parsed is Map && call.schema == 'ShotPlan') {
      body = _ShotPlanLive(data: parsed, detail: live.detail);
    } else if (parsed is Map && call.schema == 'Check') {
      body = _CheckLive(data: parsed);
    } else if (parsed != null) {
      body = JsonGrowView(value: parsed);
    } else {
      body = LiveCode(code: call.partial, label: 'RESPOSTA CHEGANDO');
    }
    return SCard(
      selected: true,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          LiveHeader(live: live, title: 'Construindo a animação 3D ao vivo'),
          const SizedBox(height: 16),
          AnimatedSwitcher(duration: const Duration(milliseconds: 180), child: body),
        ],
      ),
    );
  }
}

class _Waiting extends StatelessWidget {
  const _Waiting({required this.detail});

  final String detail;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 24),
    child: Row(
      children: [
        const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2, color: SColors.amber)),
        const SizedBox(width: 12),
        Text(detail.isEmpty ? 'Preparando…' : 'Etapa: $detail', style: SText.bodySm),
      ],
    ),
  );
}

List<Map<String, dynamic>> _maps(Object? value) {
  final out = <Map<String, dynamic>>[];
  if (value is List) {
    for (final item in value) {
      if (item is Map<String, dynamic>) out.add(item);
    }
  }
  return out;
}

/// `[r, g, b]` in 0–1 (Blender) → Color; gray while the color is not written yet.
Color rgbColor(Object? rgb) {
  if (rgb is! List || rgb.length < 3) return const Color(0xFF8A94A6);
  final channels = <int>[];
  for (final c in rgb.take(3)) {
    final v = c is num ? c.toDouble() : 0.8;
    channels.add((v.clamp(0, 1) * 255).round());
  }
  return Color.fromARGB(255, channels[0], channels[1], channels[2]);
}

// ---------------------------------------------------------------- storyboard

class _StoryboardLive extends StatelessWidget {
  const _StoryboardLive({required this.data});

  final Map data;

  @override
  Widget build(BuildContext context) {
    final objects = _maps(data['objects']);
    final shots = _maps(data['shots']);
    final writingShots = data.containsKey('shots');
    final world = <String>[];
    for (final key in ['lighting', 'ground', 'terrain', 'environment']) {
      final value = data[key];
      if (value is String && value.isNotEmpty && value != 'auto' && value != 'none') world.add('$key: $value');
    }
    return Column(
      key: const ValueKey('storyboard'),
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('TÍTULO', style: SText.labelSm),
        const SizedBox(height: 4),
        TypingText(
          '${data['title'] ?? ''}',
          typing: !data.containsKey('background') && !data.containsKey('objects'),
          style: sHeadlineOf(context),
        ),
        if (world.isNotEmpty) ...[
          const SizedBox(height: 8),
          Wrap(spacing: 6, runSpacing: 6, children: [for (final w in world) _Chip(w, SColors.textSecondary)]),
        ],
        const SizedBox(height: 16),
        LayoutBuilder(
          builder: (context, box) {
            final stage = _Stage(
              objects: objects,
              background: rgbColor(data['background']),
              stars: data['stars'] == true,
              writing: !writingShots,
            );
            final cast = _CastMaterials(objects: objects, writing: !writingShots);
            if (box.maxWidth < 900) return Column(children: [stage, const SizedBox(height: 12), cast]);
            return Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(flex: 3, child: stage),
                const SizedBox(width: 16),
                Expanded(flex: 2, child: cast),
              ],
            );
          },
        ),
        const SizedBox(height: 16),
        SectionLabel('Planos (${shots.length})'),
        _ShotStrip(shots: shots, writing: writingShots),
      ],
    );
  }
}

/// Front view of the set: every object of the cast enters (scale + fade) as soon as its `id` arrives, in its
/// color, at its location (x → horizontal, z → vertical) or, while it has none, in a row.
class _Stage extends StatelessWidget {
  const _Stage({required this.objects, required this.background, required this.stars, required this.writing});

  final List<Map<String, dynamic>> objects;
  final Color background;
  final bool stars;
  final bool writing;

  @override
  Widget build(BuildContext context) => AspectRatio(
    aspectRatio: 16 / 9,
    child: ClipRRect(
      borderRadius: sControlRadius,
      child: LayoutBuilder(
        builder: (context, box) {
          final positions = _positions(box.biggest);
          final children = <Widget>[
            Positioned.fill(
              child: CustomPaint(
                painter: _SetPainter(background: background, stars: stars),
              ),
            ),
          ];
          for (var i = 0; i < objects.length; i++) {
            final thing = objects[i];
            final at = positions[i];
            children.add(
              Positioned(
                left: at.dx - 40,
                top: at.dy - 40,
                width: 80,
                height: 92,
                child: _Actor(
                  key: ValueKey('actor-${thing['id'] ?? i}'),
                  thing: thing,
                  newest: writing && i == objects.length - 1,
                ),
              ),
            );
          }
          children.add(
            Positioned(
              left: 10,
              bottom: 8,
              child: Text('vista frontal • ${objects.length} no elenco', style: SText.monoSm),
            ),
          );
          return Stack(children: children);
        },
      ),
    ),
  );

  List<Offset> _positions(Size size) {
    final located = <int>[];
    var minX = 0.0, maxX = 0.0, minZ = 0.0, maxZ = 0.0;
    for (var i = 0; i < objects.length; i++) {
      final loc = objects[i]['location'];
      if (loc is List && loc.length >= 3 && (loc[0] != 0 || loc[2] != 0)) {
        located.add(i);
        final x = (loc[0] as num).toDouble();
        final z = (loc[2] as num).toDouble();
        if (located.length == 1) {
          minX = x;
          maxX = x;
          minZ = z;
          maxZ = z;
        }
        minX = x < minX ? x : minX;
        maxX = x > maxX ? x : maxX;
        minZ = z < minZ ? z : minZ;
        maxZ = z > maxZ ? z : maxZ;
      }
    }
    final out = <Offset>[];
    final spanX = (maxX - minX).abs() < 0.01 ? 1.0 : maxX - minX;
    final spanZ = (maxZ - minZ).abs() < 0.01 ? 1.0 : maxZ - minZ;
    var row = 0;
    final unplaced = objects.length - located.length;
    for (var i = 0; i < objects.length; i++) {
      if (located.contains(i)) {
        final loc = objects[i]['location'] as List;
        final x = ((loc[0] as num).toDouble() - minX) / spanX;
        final z = ((loc[2] as num).toDouble() - minZ) / spanZ;
        out.add(Offset(60 + x * (size.width - 120), size.height - 70 - z * (size.height - 140)));
      } else {
        final slot = (row + 1) / (unplaced + 1);
        out.add(Offset(slot * size.width, size.height * 0.62));
        row++;
      }
    }
    return out;
  }
}

class _SetPainter extends CustomPainter {
  _SetPainter({required this.background, required this.stars});

  final Color background;
  final bool stars;

  @override
  void paint(Canvas canvas, Size size) {
    final base = Color.lerp(background, SColors.recessed, 0.35)!;
    canvas.drawRect(Offset.zero & size, Paint()..color = base);
    if (stars) {
      final paint = Paint()..color = Colors.white.withValues(alpha: 0.6);
      for (var i = 0; i < 60; i++) {
        final x = (i * 97 % 1000) / 1000 * size.width;
        final y = (i * 59 % 1000) / 1000 * size.height * 0.6;
        canvas.drawCircle(Offset(x, y), (i % 3 == 0) ? 1.2 : 0.7, paint);
      }
    }
    // perspective floor grid: the set where the cast stands
    final grid = Paint()
      ..color = SColors.borderStrong.withValues(alpha: 0.6)
      ..strokeWidth = 1;
    final horizon = size.height * 0.55;
    for (var i = 0; i <= 12; i++) {
      final x = size.width * i / 12;
      canvas.drawLine(Offset(size.width / 2 + (x - size.width / 2) * 0.25, horizon), Offset(x, size.height), grid);
    }
    for (var i = 1; i <= 6; i++) {
      final t = i / 6;
      final y = horizon + (size.height - horizon) * t * t;
      canvas.drawLine(Offset(0, y), Offset(size.width, y), grid);
    }
  }

  @override
  bool shouldRepaint(_SetPainter oldDelegate) => oldDelegate.background != background || oldDelegate.stars != stars;
}

/// One object of the cast: a glyph by kind, in its material color, entering with scale and fade.
class _Actor extends StatelessWidget {
  const _Actor({super.key, required this.thing, required this.newest});

  final Map<String, dynamic> thing;
  final bool newest;

  @override
  Widget build(BuildContext context) {
    final material = thing['material'];
    final color = rgbColor(material is Map ? material['color'] : null);
    final kind = '${thing['kind'] ?? ''}';
    return TweenAnimationBuilder<double>(
      tween: Tween(begin: 0, end: 1),
      duration: const Duration(milliseconds: 420),
      curve: Curves.easeOutBack,
      builder: (context, t, child) => Opacity(
        opacity: t.clamp(0, 1),
        child: Transform.scale(scale: 0.6 + 0.4 * t, child: child),
      ),
      child: Column(
        children: [
          Container(
            width: 60,
            height: 60,
            decoration: BoxDecoration(
              border: Border.all(color: newest ? SColors.amber : Colors.transparent),
              borderRadius: sControlRadius,
            ),
            child: CustomPaint(
              painter: _GlyphPainter(kind: kind, color: color, text: '${thing['text'] ?? ''}'),
            ),
          ),
          const SizedBox(height: 4),
          Text(
            '${thing['id'] ?? '…'}',
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: SText.monoSm.copyWith(color: newest ? SColors.amber : SColors.text),
          ),
        ],
      ),
    );
  }
}

const _round = {
  'sphere',
  'sun',
  'mercury',
  'venus',
  'earth',
  'moon',
  'mars',
  'jupiter',
  'saturn',
  'uranus',
  'neptune',
  'wafer',
};
const _people = {'astronaut', 'person'};

class _GlyphPainter extends CustomPainter {
  _GlyphPainter({required this.kind, required this.color, required this.text});

  final String kind;
  final Color color;
  final String text;

  @override
  void paint(Canvas canvas, Size size) {
    final center = size.center(Offset.zero);
    final fill = Paint()..color = color;
    final shade = Paint()..color = Colors.black.withValues(alpha: 0.25);
    if (_round.contains(kind)) {
      canvas.drawCircle(center, size.width * 0.34, fill);
      canvas.drawCircle(center.translate(6, 6), size.width * 0.22, shade);
      if (kind == 'saturn') {
        canvas.drawOval(
          Rect.fromCenter(center: center, width: size.width * 0.95, height: size.height * 0.22),
          Paint()
            ..color = color
            ..style = PaintingStyle.stroke
            ..strokeWidth = 2,
        );
      }
    } else if (_people.contains(kind)) {
      canvas.drawCircle(center.translate(0, -16), 8, fill);
      canvas.drawRRect(
        RRect.fromRectAndRadius(
          Rect.fromCenter(center: center.translate(0, 8), width: 22, height: 30),
          const Radius.circular(8),
        ),
        fill,
      );
    } else if (kind == 'cone') {
      final path = Path()
        ..moveTo(center.dx, 8)
        ..lineTo(size.width - 10, size.height - 10)
        ..lineTo(10, size.height - 10)
        ..close();
      canvas.drawPath(path, fill);
    } else if (kind == 'text' || kind == 'icon') {
      final painter = TextPainter(
        text: TextSpan(
          text: text.isEmpty ? 'Aa' : text,
          style: SText.labelLg.copyWith(color: color),
        ),
        textDirection: TextDirection.ltr,
        maxLines: 2,
        ellipsis: '…',
      )..layout(maxWidth: size.width);
      painter.paint(canvas, center - Offset(painter.width / 2, painter.height / 2));
    } else {
      final rect = Rect.fromCenter(center: center, width: size.width * 0.62, height: size.height * 0.62);
      canvas.drawRRect(RRect.fromRectAndRadius(rect, const Radius.circular(4)), fill);
      canvas.drawRect(Rect.fromLTWH(rect.right - 10, rect.top + 4, 10, rect.height - 4), shade);
    }
  }

  @override
  bool shouldRepaint(_GlyphPainter oldDelegate) =>
      oldDelegate.kind != kind || oldDelegate.color != color || oldDelegate.text != text;
}

/// The material being chosen for each object: color swatch, finish and Poly Haven texture.
class _CastMaterials extends StatelessWidget {
  const _CastMaterials({required this.objects, required this.writing});

  final List<Map<String, dynamic>> objects;
  final bool writing;

  @override
  Widget build(BuildContext context) {
    final rows = <Widget>[];
    for (var i = 0; i < objects.length; i++) {
      final thing = objects[i];
      final material = thing['material'] is Map ? thing['material'] as Map : const {};
      final newest = writing && i == objects.length - 1;
      final texture = '${material['texture'] ?? ''}';
      final finish = '${material['finish'] ?? ''}';
      final asset = '${thing['asset'] ?? ''}';
      final parts = <String>[];
      if (finish.isNotEmpty) parts.add(finish);
      if (texture.isNotEmpty) parts.add('textura $texture');
      if (asset.isNotEmpty) parts.add('asset $asset');
      rows.add(
        Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: Row(
            children: [
              AnimatedContainer(
                duration: const Duration(milliseconds: 300),
                width: 28,
                height: 28,
                decoration: BoxDecoration(
                  color: rgbColor(material['color']),
                  borderRadius: BorderRadius.circular(6),
                  border: Border.all(color: newest ? SColors.amber : SColors.border),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('${thing['id'] ?? '…'} • ${thing['kind'] ?? ''}', style: SText.labelLg),
                    TypingText(
                      parts.isEmpty ? 'escolhendo material…' : parts.join(' • '),
                      typing: newest,
                      maxLines: 1,
                      style: SText.monoSm.copyWith(color: newest ? SColors.amber : SColors.textSecondary),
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
      children: [
        const SectionLabel('Elenco & materiais'),
        if (rows.isEmpty) Text('A LLM ainda está escolhendo o elenco…', style: SText.bodySm),
        ...rows,
      ],
    );
  }
}

/// Shots as a strip: width by length, the beat being typed in the last one.
class _ShotStrip extends StatelessWidget {
  const _ShotStrip({required this.shots, required this.writing});

  final List<Map<String, dynamic>> shots;
  final bool writing;

  @override
  Widget build(BuildContext context) {
    if (shots.isEmpty) return Text('Os planos aparecem depois do elenco.', style: SText.bodySm);
    return LayoutBuilder(builder: (context, box) => _strip(box.maxWidth / shots.length < 90));
  }

  /// [scroll]: too many shots for the width (phone), so each one gets a readable width and the strip scrolls.
  Widget _strip(bool scroll) {
    final cards = <Widget>[];
    for (var i = 0; i < shots.length; i++) {
      final shot = shots[i];
      final seconds = shot['seconds'] is num ? (shot['seconds'] as num).toDouble() : 7.5;
      final newest = writing && i == shots.length - 1;
      final card = TweenAnimationBuilder<double>(
            key: ValueKey('shot-$i'),
            tween: Tween(begin: 0, end: 1),
            duration: const Duration(milliseconds: 360),
            builder: (context, t, child) => Opacity(opacity: t, child: child),
            child: Container(
              margin: const EdgeInsets.only(right: 4),
              padding: const EdgeInsets.all(8),
              height: 96,
              decoration: BoxDecoration(
                color: newest ? SColors.amberContainer : SColors.surface,
                borderRadius: sControlRadius,
                border: Border.all(color: newest ? SColors.amber : SColors.border),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'P${i + 1} • ${seconds.toStringAsFixed(1)} s • ${shot['subject'] ?? ''}',
                    style: SText.monoSm,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                  const SizedBox(height: 4),
                  Expanded(
                    child: TypingText(
                      '${shot['beat'] ?? ''}',
                      typing: newest,
                      maxLines: 3,
                      style: SText.bodySm.copyWith(color: SColors.text),
                    ),
                  ),
                ],
              ),
            ),
      );
      final flex = (seconds * 10).round().clamp(10, 200);
      if (scroll) {
        cards.add(SizedBox(width: 90 + flex * 0.6, child: card));
      } else {
        cards.add(Expanded(flex: flex, child: card));
      }
    }
    if (scroll) return SingleChildScrollView(scrollDirection: Axis.horizontal, child: Row(children: cards));
    return Row(children: cards);
  }
}

// ---------------------------------------------------------------- one shot

class _ShotPlanLive extends StatelessWidget {
  const _ShotPlanLive({required this.data, required this.detail});

  final Map data;
  final String detail;

  @override
  Widget build(BuildContext context) {
    final actions = _maps(data['actions']);
    final captions = data['captions'] is List ? data['captions'] as List : const [];
    final camera = [
      ('Enquadramento', '${data['framing'] ?? '…'}', Icons.crop_free),
      ('Ângulo', '${data['angle'] ?? '…'}', Icons.threesixty),
      ('Movimento', '${data['move'] ?? '…'}', Icons.videocam_outlined),
    ];
    return Column(
      key: const ValueKey('shot'),
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('Planejando ${detail.replaceFirst('shot', 'plano')}', style: sHeadlineOf(context)),
        const SizedBox(height: 12),
        _cameraCards(context, camera),
        const SizedBox(height: 12),
        const SectionLabel('Legendas'),
        if (captions.isEmpty) Text('—', style: SText.bodySm),
        for (var i = 0; i < captions.length; i++)
          TypingText(
            '${captions[i]}',
            typing: i == captions.length - 1 && !data.containsKey('actions'),
            style: SText.titleMd,
          ),
        const SizedBox(height: 12),
        SectionLabel('Ações (${actions.length})'),
        for (var i = 0; i < actions.length; i++)
          Padding(
            padding: const EdgeInsets.only(bottom: 6),
            child: Wrap(
              crossAxisAlignment: WrapCrossAlignment.center,
              runSpacing: 4,
              children: [
                _Chip('${actions[i]['kind'] ?? '…'}', i == actions.length - 1 ? SColors.amber : SColors.success),
                const SizedBox(width: 8),
                Text('${actions[i]['target'] ?? ''}', style: SText.labelLg),
                const SizedBox(width: 8),
                Text('${actions[i]['start'] ?? 0}s → ${actions[i]['end'] ?? '…'}s', style: SText.monoSm),
                if ('${actions[i]['cue'] ?? ''}'.isNotEmpty) ...[
                  const SizedBox(width: 8),
                  Text('na palavra "${actions[i]['cue']}"', style: SText.bodySm),
                ],
              ],
            ),
          ),
      ],
    );
  }

  /// Framing, angle and move side by side; stacked on the phone, where three cards would cut the labels.
  Widget _cameraCards(BuildContext context, List<(String, String, IconData)> camera) {
    final cards = <Widget>[];
    for (final (label, value, icon) in camera) {
      cards.add(
        SCard(
          padding: const EdgeInsets.all(12),
          child: Row(
            children: [
              Icon(icon, size: 20, color: SColors.amber),
              const SizedBox(width: 8),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(label.toUpperCase(), style: SText.labelSm, maxLines: 1, overflow: TextOverflow.ellipsis),
                    Text(value, style: SText.labelLg, maxLines: 1, overflow: TextOverflow.ellipsis),
                  ],
                ),
              ),
            ],
          ),
        ),
      );
    }
    if (isPhone(context)) return Column(spacing: 8, children: cards);
    final row = <Widget>[];
    for (final c in cards) {
      row.add(Expanded(child: Padding(padding: const EdgeInsets.only(right: 8), child: c)));
    }
    return Row(children: row);
  }
}

// ---------------------------------------------------------------- visual critic

class _CheckLive extends StatelessWidget {
  const _CheckLive({required this.data});

  final Map data;

  @override
  Widget build(BuildContext context) {
    final shown = data['shown'] is List ? data['shown'] as List : const [];
    final issues = data['issues'] is List ? data['issues'] as List : const [];
    return Column(
      key: const ValueKey('check'),
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('Crítico visual conferindo os quadros', style: sHeadlineOf(context)),
        const SizedBox(height: 12),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            for (var i = 0; i < shown.length; i++)
              _Chip(
                'item ${i + 1} ${shown[i] == true ? 'visível' : 'faltando'}',
                shown[i] == true ? SColors.success : SColors.danger,
              ),
          ],
        ),
        const SizedBox(height: 12),
        for (var i = 0; i < issues.length; i++)
          Padding(
            padding: const EdgeInsets.only(bottom: 4),
            child: TypingText(
              '• ${issues[i]}',
              typing: i == issues.length - 1,
              style: SText.bodySm.copyWith(color: SColors.text),
            ),
          ),
      ],
    );
  }
}

class _Chip extends StatelessWidget {
  const _Chip(this.text, this.color);

  final String text;
  final Color color;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 3),
    decoration: BoxDecoration(
      color: color.withValues(alpha: 0.12),
      borderRadius: BorderRadius.circular(999),
      border: Border.all(color: color.withValues(alpha: 0.5)),
    ),
    child: Text(text, style: SText.monoSm.copyWith(color: color)),
  );
}

/// Shared with the page: reads the list of live processes.
List<LiveBuild> liveBuildsOf(List<dynamic> items) {
  final out = <LiveBuild>[];
  for (final item in items) {
    out.add(LiveBuild.fromJson(item as Json));
  }
  return out;
}
