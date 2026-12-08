import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../models.dart' show Json;
import '../ui/solumia.dart';

/// Scenes of the live preview, in the order of the timeline.
const previewScenes = ['Abertura', 'Dado em destaque', 'Comparação', 'Citação', 'Encerramento'];

/// Colors and fonts of the style as being edited: palette from the Identity fields, fonts from `pele`.
class PreviewLook {
  PreviewLook({required Map<String, Color> palette, required Json style})
    : background = palette['fundo'] ?? const Color(0xFF070B18),
      surface = palette['fundo2'] ?? const Color(0xFF10162A),
      text = palette['texto'] ?? Colors.white,
      accent = palette['destaque'] ?? SColors.amber,
      support = palette['apoio'] ?? const Color(0xFF9DB4FF),
      contrast = palette['acento'] ?? SColors.danger,
      titleFont = _font(style, 'fonte_destaque'),
      bodyFont = _font(style, 'fonte_texto'),
      quoteFont = _font(style, 'fonte_editorial'),
      motion = style['movimento'] as Json? ?? const {};

  final Color background;
  final Color surface;
  final Color text;
  final Color accent;
  final Color support;
  final Color contrast;
  final String? titleFont;
  final String? bodyFont;
  final String? quoteFont;
  final Json motion;

  static String? _font(Json style, String role) {
    final skin = style['pele'] as Json? ?? const {};
    final value = '${skin[role] ?? ''}';
    return value.isEmpty || value == 'null' ? null : value;
  }

  /// Entry curve of the style's `movimento.curva`.
  Curve get curve => switch ('${motion['curva'] ?? ''}') {
    'firme' => Curves.easeOutQuart,
    'elastica' => Curves.elasticOut,
    'linear' => Curves.linear,
    _ => Curves.easeOutCubic,
  };

  /// Entry length in seconds (`movimento.entrada_s`), kept between 0.2 and 2.
  double get entrySeconds {
    final value = motion['entrada_s'];
    final seconds = value is num ? value.toDouble() : 0.6;
    return seconds.clamp(0.2, 2.0);
  }

  String get entry => '${motion['entrada'] ?? 'fade_deslize'}';
}

/// Live preview of the style (reference screen 5, center): format (16:9, 9:16 or both), scene, zoom, the
/// frame drawn with the palette and fonts being edited and the entry animation of the style's motion,
/// looping while visible (pause button), and the timeline of the five scenes.
class StylePreview extends StatefulWidget {
  const StylePreview({super.key, required this.palette, required this.style});

  final Map<String, Color> palette;
  final Json style;

  @override
  State<StylePreview> createState() => _StylePreviewState();
}

class _StylePreviewState extends State<StylePreview> with SingleTickerProviderStateMixin {
  late final AnimationController _loop = AnimationController(vsync: this, duration: const Duration(milliseconds: 3200))
    ..repeat();
  String _format = '16:9';
  int _scene = 1;
  double _zoom = 0.75;
  bool _paused = false;

  @override
  void dispose() {
    _loop.dispose();
    super.dispose();
  }

  void _togglePause() {
    setState(() => _paused = !_paused);
    if (_paused) {
      _loop.stop();
    } else {
      _loop.repeat();
    }
  }

  @override
  Widget build(BuildContext context) {
    final look = PreviewLook(palette: widget.palette, style: widget.style);
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: const BoxDecoration(
        color: SColors.background,
        border: Border(bottom: BorderSide(color: SColors.border)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _toolbar(),
          const SizedBox(height: 12),
          SizedBox(height: 260 * _zoom / 0.75, child: Center(child: _frames(look))),
          const SizedBox(height: 12),
          _timeline(look),
        ],
      ),
    );
  }

  Widget _toolbar() => Wrap(
    spacing: 8,
    runSpacing: 8,
    crossAxisAlignment: WrapCrossAlignment.center,
    children: [
      SegmentedButton<String>(
        showSelectedIcon: false,
        segments: const [
          ButtonSegment(value: '16:9', label: Text('16:9')),
          ButtonSegment(value: '9:16', label: Text('9:16')),
          ButtonSegment(value: 'ambos', label: Text('Lado a lado')),
        ],
        selected: {_format},
        onSelectionChanged: (v) => setState(() => _format = v.first),
      ),
      DropdownButton<int>(
        value: _scene,
        underline: const SizedBox.shrink(),
        items: [
          for (var i = 0; i < previewScenes.length; i++)
            DropdownMenuItem(value: i, child: Text('Cena: ${previewScenes[i]}')),
        ],
        onChanged: (v) => setState(() => _scene = v ?? 1),
      ),
      SegmentedButton<double>(
        showSelectedIcon: false,
        segments: const [
          ButtonSegment(value: 0.75, label: Text('75%')),
          ButtonSegment(value: 1.0, label: Text('100%')),
        ],
        selected: {_zoom},
        onSelectionChanged: (v) => setState(() => _zoom = v.first),
      ),
      IconButton(
        onPressed: _togglePause,
        icon: Icon(_paused ? Icons.play_arrow : Icons.pause),
        tooltip: _paused ? 'Reproduzir' : 'Pausar',
      ),
    ],
  );

  Widget _frames(PreviewLook look) {
    final height = 260 * _zoom / 0.75;
    final wide = _Frame(look: look, scene: _scene, animation: _loop, width: height * 16 / 9, height: height);
    final tall = _Frame(look: look, scene: _scene, animation: _loop, width: height * 9 / 16, height: height);
    if (_format == '9:16') return tall;
    if (_format == '16:9') return FittedBox(child: wide);
    return FittedBox(child: Row(children: [wide, const SizedBox(width: 16), tall]));
  }

  Widget _timeline(PreviewLook look) => SizedBox(
    height: 72,
    child: Row(
      children: [
        for (var i = 0; i < previewScenes.length; i++)
          Expanded(
            child: Padding(
              padding: const EdgeInsets.only(right: 8),
              child: InkWell(
                onTap: () => setState(() => _scene = i),
                borderRadius: sControlRadius,
                child: Container(
                  decoration: BoxDecoration(
                    borderRadius: sControlRadius,
                    border: Border.all(color: i == _scene ? SColors.primary : SColors.border, width: i == _scene ? 2 : 1),
                  ),
                  child: Column(
                    children: [
                      Expanded(
                        child: ClipRRect(
                          borderRadius: const BorderRadius.vertical(top: Radius.circular(7)),
                          child: LayoutBuilder(
                            builder: (context, box) => _Frame(
                              look: look,
                              scene: i,
                              animation: const AlwaysStoppedAnimation(0.6),
                              width: box.maxWidth,
                              height: box.maxHeight,
                            ),
                          ),
                        ),
                      ),
                      Padding(
                        padding: const EdgeInsets.symmetric(vertical: 2),
                        child: Text(previewScenes[i], style: SText.monoSm, maxLines: 1, overflow: TextOverflow.ellipsis),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),
      ],
    ),
  );
}

/// One frame of the preview: [animation] runs 0→1 per loop; the entry takes the style's length and curve,
/// then the scene holds until the loop restarts.
class _Frame extends StatelessWidget {
  const _Frame({
    required this.look,
    required this.scene,
    required this.animation,
    required this.width,
    required this.height,
  });

  final PreviewLook look;
  final int scene;
  final Animation<double> animation;
  final double width;
  final double height;

  @override
  Widget build(BuildContext context) => SizedBox(
    width: width,
    height: height,
    child: ClipRect(
      child: AnimatedBuilder(
        animation: animation,
        builder: (context, _) {
          final share = look.entrySeconds / 3.2;
          final raw = (animation.value / share).clamp(0.0, 1.0);
          final t = look.curve.transform(raw);
          return CustomPaint(
            painter: _ScenePainter(look: look, scene: scene, t: t, raw: raw),
            size: Size(width, height),
          );
        },
      ),
    ),
  );
}

class _ScenePainter extends CustomPainter {
  _ScenePainter({required this.look, required this.scene, required this.t, required this.raw});

  final PreviewLook look;
  final int scene;

  /// Entry progress after the curve (may overshoot with the elastic curve) and before it.
  final double t;
  final double raw;

  @override
  void paint(Canvas canvas, Size size) {
    canvas.drawRect(Offset.zero & size, Paint()..color = look.background);
    final unit = math.min(size.width, size.height) / 100;
    canvas.save();
    _applyEntry(canvas, size, unit);
    switch (scene) {
      case 0:
        _opening(canvas, size, unit);
      case 1:
        _ring(canvas, size, unit);
      case 2:
        _bars(canvas, size, unit);
      case 3:
        _quote(canvas, size, unit);
      default:
        _closing(canvas, size, unit);
    }
    canvas.restore();
    _watermark(canvas, size, unit);
  }

  /// Entry of the style: slide, scale or reveal; the fade is applied by each element's alpha.
  void _applyEntry(Canvas canvas, Size size, double unit) {
    final entry = look.entry;
    if (entry.contains('deslize')) {
      canvas.translate(0, (1 - t) * 8 * unit);
    } else if (entry == 'escala') {
      final scale = 0.96 + 0.04 * t;
      canvas.translate(size.width / 2, size.height / 2);
      canvas.scale(scale);
      canvas.translate(-size.width / 2, -size.height / 2);
    } else if (entry == 'revelar' || entry == 'mascara') {
      canvas.clipRect(Rect.fromLTWH(0, 0, size.width * raw, size.height));
    }
  }

  double get _alpha {
    if (look.entry == 'revelar' || look.entry == 'mascara') return 1;
    return raw.clamp(0.0, 1.0);
  }

  TextPainter _text(String value, double fontSize, Color color, String? font, {FontWeight weight = FontWeight.w600, double maxWidth = 1e6}) {
    final painter = TextPainter(
      text: TextSpan(
        text: value,
        style: TextStyle(
          color: color.withValues(alpha: color.a * _alpha),
          fontSize: fontSize,
          fontFamily: font,
          fontWeight: weight,
          fontFeatures: SText.tabular,
          height: 1.15,
        ),
      ),
      textDirection: TextDirection.ltr,
      textAlign: TextAlign.center,
    );
    painter.layout(maxWidth: maxWidth);
    return painter;
  }

  void _centered(Canvas canvas, TextPainter painter, Offset center) {
    painter.paint(canvas, center - Offset(painter.width / 2, painter.height / 2));
  }

  void _opening(Canvas canvas, Size size, double unit) {
    final title = _text('Além do horizonte', 11 * unit, look.text, look.titleFont, maxWidth: size.width * 0.85);
    _centered(canvas, title, Offset(size.width / 2, size.height * 0.45));
    final line = Paint()
      ..color = look.accent.withValues(alpha: _alpha)
      ..strokeWidth = 1.2 * unit;
    final half = size.width * 0.18 * t.clamp(0.0, 1.2);
    final y = size.height * 0.45 + title.height / 2 + 4 * unit;
    canvas.drawLine(Offset(size.width / 2 - half, y), Offset(size.width / 2 + half, y), line);
    final sub = _text('EPISÓDIO 08', 4 * unit, look.support, look.bodyFont, weight: FontWeight.w500);
    _centered(canvas, sub, Offset(size.width / 2, y + 8 * unit));
  }

  void _ring(Canvas canvas, Size size, double unit) {
    final center = Offset(size.width / 2, size.height * 0.46);
    final radius = 26 * unit;
    final track = Paint()
      ..color = look.surface
      ..style = PaintingStyle.stroke
      ..strokeWidth = 5 * unit;
    canvas.drawCircle(center, radius, track);
    final arc = Paint()
      ..color = look.accent.withValues(alpha: _alpha)
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round
      ..strokeWidth = 5 * unit;
    final share = 0.817 * t.clamp(0.0, 1.0);
    canvas.drawArc(Rect.fromCircle(center: center, radius: radius), -math.pi / 2, 2 * math.pi * share, false, arc);
    final value = (81.7 * t.clamp(0.0, 1.0)).toStringAsFixed(1).replaceAll('.', ',');
    _centered(canvas, _text('$value%', 10 * unit, look.text, look.titleFont), center);
    final label = _text('da massa da galáxia é invisível', 4 * unit, look.support, look.bodyFont, weight: FontWeight.w400);
    _centered(canvas, label, Offset(size.width / 2, center.dy + radius + 10 * unit));
  }

  void _bars(Canvas canvas, Size size, double unit) {
    final base = size.height * 0.78;
    final width = 16 * unit;
    final full = size.height * 0.5;
    final heights = [full * 0.5, full];
    final colors = [look.support, look.accent];
    final labels = ['Antes', 'Depois'];
    for (var i = 0; i < 2; i++) {
      final x = size.width / 2 + (i == 0 ? -1.4 : 0.4) * width;
      final h = heights[i] * t.clamp(0.0, 1.2);
      final rect = RRect.fromRectAndRadius(Rect.fromLTWH(x, base - h, width, h), Radius.circular(2 * unit));
      canvas.drawRRect(rect, Paint()..color = colors[i].withValues(alpha: _alpha));
      _centered(canvas, _text(labels[i], 3.6 * unit, look.text, look.bodyFont, weight: FontWeight.w400), Offset(x + width / 2, base + 5 * unit));
    }
    _centered(canvas, _text('2x', 9 * unit, look.accent, look.titleFont), Offset(size.width / 2, size.height * 0.16));
  }

  void _quote(Canvas canvas, Size size, double unit) {
    final card = RRect.fromRectAndRadius(
      Rect.fromCenter(center: Offset(size.width / 2, size.height / 2), width: size.width * 0.8, height: size.height * 0.55),
      Radius.circular(3 * unit),
    );
    canvas.drawRRect(card, Paint()..color = look.surface.withValues(alpha: _alpha));
    canvas.drawRect(
      Rect.fromLTWH(card.left, card.top, 1.2 * unit, card.height),
      Paint()..color = look.accent.withValues(alpha: _alpha),
    );
    final quote = _text(
      '"Nem a luz consegue voltar."',
      6 * unit,
      look.text,
      look.quoteFont ?? look.titleFont,
      weight: FontWeight.w500,
      maxWidth: card.width * 0.85,
    );
    _centered(canvas, quote, Offset(size.width / 2, size.height * 0.46));
    final author = _text('EHT Collaboration, 2019', 3.6 * unit, look.accent, look.bodyFont, weight: FontWeight.w600);
    _centered(canvas, author, Offset(size.width / 2, size.height * 0.62));
  }

  void _closing(Canvas canvas, Size size, double unit) {
    _centered(canvas, _text('Inscreva-se', 9 * unit, look.text, look.titleFont), Offset(size.width / 2, size.height * 0.42));
    final button = RRect.fromRectAndRadius(
      Rect.fromCenter(center: Offset(size.width / 2, size.height * 0.62), width: 34 * unit * t.clamp(0.0, 1.2), height: 9 * unit),
      Radius.circular(4.5 * unit),
    );
    canvas.drawRRect(button, Paint()..color = look.accent.withValues(alpha: _alpha));
  }

  void _watermark(Canvas canvas, Size size, double unit) {
    final mark = TextPainter(
      text: TextSpan(
        text: '●',
        style: TextStyle(color: look.text.withValues(alpha: 0.35), fontSize: 4 * unit),
      ),
      textDirection: TextDirection.ltr,
    )..layout();
    mark.paint(canvas, Offset(size.width - mark.width - 3 * unit, size.height - mark.height - 2 * unit));
  }

  @override
  bool shouldRepaint(_ScenePainter oldDelegate) => true;
}
