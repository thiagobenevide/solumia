import 'package:flutter/material.dart';

import 'solumia.dart';

/// State of one funnel layer: done (green), active (blue, open), running (amber: AI or render working),
/// warn, error or pending (dim, nothing flows yet).
enum LayerState { done, active, running, warn, error, pending }

LayerState layerStateOf(String status) => switch (status) {
  'ok' => LayerState.done,
  'running' || 'rodando' => LayerState.running,
  'warn' => LayerState.warn,
  'error' || 'erro' => LayerState.error,
  _ => LayerState.pending,
};

class FunnelLayer {
  const FunnelLayer({required this.title, this.detail = '', this.icon, this.state = LayerState.pending, this.onTap});

  final String title;
  final String detail;
  final IconData? icon;
  final LayerState state;
  final VoidCallback? onTap;
}

/// Horizontal funnel of the reference: chevrons tapered from the largest to the smallest (height and width
/// shrink layer by layer), data packets running along each layer that already carries data and a light
/// sweep passing from one layer to the next, so it always reads as a flow.
class LayerFunnel extends StatefulWidget {
  const LayerFunnel({
    super.key,
    required this.layers,
    this.maxHeight = 80,
    this.minHeight = 52,
    this.minLayerWidth = 150,
    this.numbered = true,
  });

  final List<FunnelLayer> layers;
  final double maxHeight;
  final double minHeight;

  /// Below this width per layer the funnel scrolls sideways instead of squeezing the labels.
  final double minLayerWidth;
  final bool numbered;

  @override
  State<LayerFunnel> createState() => _LayerFunnelState();
}

class _LayerFunnelState extends State<LayerFunnel> with SingleTickerProviderStateMixin {
  late final AnimationController _flow = AnimationController(vsync: this, duration: const Duration(milliseconds: 2400))
    ..repeat();

  @override
  void dispose() {
    _flow.dispose();
    super.dispose();
  }

  // phone: lower and narrower chevrons, so the funnel does not eat the screen above the content
  bool _phone = false;

  double get _maxHeight => _phone && widget.maxHeight > 64 ? 64 : widget.maxHeight;

  double get _minHeight => _phone && widget.minHeight > 44 ? 44 : widget.minHeight;

  double get _minLayerWidth => _phone && widget.minLayerWidth > 112 ? 112 : widget.minLayerWidth;

  double _heightOf(int index) {
    final count = widget.layers.length;
    if (count <= 1) return _maxHeight;
    return _maxHeight - (_maxHeight - _minHeight) * index / (count - 1);
  }

  /// Width weight: the first layer is the widest, the last ~70% of it.
  double _weightOf(int index) {
    final count = widget.layers.length;
    if (count <= 1) return 1;
    return 1 - 0.3 * index / (count - 1);
  }

  @override
  Widget build(BuildContext context) {
    _phone = isPhone(context);
    return _frame();
  }

  Widget _frame() => Container(
    height: _maxHeight + 24,
    padding: const EdgeInsets.symmetric(horizontal: 12),
    decoration: BoxDecoration(
      color: SColors.recessed,
      borderRadius: sCardRadius,
      border: Border.all(color: SColors.border),
    ),
    child: LayoutBuilder(
      builder: (context, box) {
        var total = 0.0;
        for (var i = 0; i < widget.layers.length; i++) {
          total += _weightOf(i);
        }
        final needed = _minLayerWidth * total;
        final width = box.maxWidth > needed ? box.maxWidth : needed;
        final row = SizedBox(width: width, child: _row(width, total));
        if (width <= box.maxWidth) return row;
        return SingleChildScrollView(scrollDirection: Axis.horizontal, child: row);
      },
    ),
  );

  Widget _row(double width, double total) {
    final children = <Widget>[];
    const gap = 4.0;
    final usable = width - gap * (widget.layers.length - 1);
    for (var i = 0; i < widget.layers.length; i++) {
      if (i > 0) children.add(const SizedBox(width: gap));
      children.add(
        SizedBox(
          width: usable * _weightOf(i) / total,
          height: _maxHeight + 12,
          child: Center(
            child: _Layer(
              layer: widget.layers[i],
              number: widget.numbered ? i + 1 : null,
              first: i == 0,
              height: _heightOf(i),
              flow: _flow,
              phase: i / widget.layers.length,
            ),
          ),
        ),
      );
    }
    return Row(children: children);
  }
}

class _Palette {
  const _Palette(this.fill, this.border, this.text, this.accent, this.packets);

  final Color fill;
  final Color border;
  final Color text;
  final Color accent;
  final Color? packets;
}

_Palette _paletteOf(LayerState state) => switch (state) {
  LayerState.done => const _Palette(
    SColors.successContainer,
    SColors.success,
    SColors.text,
    SColors.success,
    SColors.success,
  ),
  LayerState.active => const _Palette(SColors.primary, SColors.primaryHover, Colors.white, Colors.white, Colors.white),
  LayerState.running => const _Palette(
    SColors.amberContainer,
    SColors.amber,
    SColors.text,
    SColors.amber,
    SColors.amber,
  ),
  LayerState.warn => const _Palette(SColors.amberContainer, SColors.amber, SColors.text, SColors.amber, null),
  LayerState.error => const _Palette(SColors.dangerContainer, SColors.danger, SColors.text, SColors.danger, null),
  LayerState.pending => const _Palette(
    SColors.surface,
    SColors.border,
    SColors.textSecondary,
    SColors.textDisabled,
    null,
  ),
};

IconData _iconOf(LayerState state) => switch (state) {
  LayerState.done => Icons.check_circle,
  LayerState.running => Icons.autorenew,
  LayerState.warn => Icons.warning_amber_rounded,
  LayerState.error => Icons.error_outline,
  LayerState.pending => Icons.radio_button_unchecked,
  LayerState.active => Icons.adjust,
};

class _Layer extends StatefulWidget {
  const _Layer({
    required this.layer,
    required this.number,
    required this.first,
    required this.height,
    required this.flow,
    required this.phase,
  });

  final FunnelLayer layer;
  final int? number;
  final bool first;
  final double height;
  final Animation<double> flow;
  final double phase;

  @override
  State<_Layer> createState() => _LayerState();
}

class _LayerState extends State<_Layer> {
  bool _hover = false;

  @override
  Widget build(BuildContext context) {
    final layer = widget.layer;
    final active = layer.state == LayerState.active;
    final palette = _paletteOf(layer.state);
    final fill = _hover && !active ? SColors.hover : palette.fill;
    final title = widget.number == null ? layer.title : '${widget.number}. ${layer.title}';
    final body = CustomPaint(
      painter: _ChevronPainter(
        first: widget.first,
        fill: fill,
        border: palette.border,
        borderWidth: active ? 2 : 1,
        flow: widget.flow,
        phase: widget.phase,
        packets: palette.packets,
        sweep: layer.state != LayerState.pending,
      ),
      child: Padding(
        padding: EdgeInsets.fromLTRB(widget.first ? 14 : 22, 4, 18, 4),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(layer.icon ?? _iconOf(layer.state), size: 16, color: palette.accent),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(
                    title,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: SText.labelLg.copyWith(color: palette.text, fontWeight: FontWeight.w600),
                  ),
                ),
              ],
            ),
            if (layer.detail.isNotEmpty)
              Padding(
                padding: const EdgeInsets.only(left: 22, top: 2),
                child: Text(
                  layer.detail,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: SText.labelSm.copyWith(
                    color: active ? Colors.white : palette.accent,
                    letterSpacing: 0,
                    fontFeatures: SText.tabular,
                  ),
                ),
              ),
          ],
        ),
      ),
    );
    Widget shaped = SizedBox(height: widget.height, width: double.infinity, child: body);
    if (active) {
      shaped = Stack(
        clipBehavior: Clip.none,
        children: [
          Transform.scale(scale: 1.03, child: shaped),
          const Positioned(left: 0, right: 0, bottom: -9, child: Center(child: _Caret())),
        ],
      );
    }
    return MouseRegion(
      cursor: layer.onTap == null ? MouseCursor.defer : SystemMouseCursors.click,
      onEnter: (_) => setState(() => _hover = true),
      onExit: (_) => setState(() => _hover = false),
      child: GestureDetector(
        onTap: layer.onTap,
        child: Tooltip(
          message: layer.detail.isEmpty ? layer.title : '${layer.title}: ${layer.detail}',
          waitDuration: const Duration(milliseconds: 600),
          child: shaped,
        ),
      ),
    );
  }
}

/// Small triangle under the active layer, pointing at the content it opened.
class _Caret extends StatelessWidget {
  const _Caret();

  @override
  Widget build(BuildContext context) => CustomPaint(size: const Size(12, 6), painter: _CaretPainter());
}

class _CaretPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final path = Path()
      ..moveTo(0, 0)
      ..lineTo(size.width, 0)
      ..lineTo(size.width / 2, size.height)
      ..close();
    canvas.drawPath(path, Paint()..color = Colors.white);
  }

  @override
  bool shouldRepaint(_CaretPainter oldDelegate) => false;
}

/// Chevron with notch (except the first), border, sweeping light band and running packets at the bottom.
/// Repaints with [flow], so only the painter redraws on each frame.
class _ChevronPainter extends CustomPainter {
  _ChevronPainter({
    required this.first,
    required this.fill,
    required this.border,
    required this.borderWidth,
    required this.flow,
    required this.phase,
    required this.packets,
    required this.sweep,
  }) : super(repaint: flow);

  final bool first;
  final Color fill;
  final Color border;
  final double borderWidth;
  final Animation<double> flow;
  final double phase;
  final Color? packets;
  final bool sweep;

  static const double point = 10;

  Path _shape(Size size) {
    final path = Path()
      ..moveTo(0, 0)
      ..lineTo(size.width - point, 0)
      ..lineTo(size.width, size.height / 2)
      ..lineTo(size.width - point, size.height)
      ..lineTo(0, size.height);
    if (!first) path.lineTo(point, size.height / 2);
    path.close();
    return path;
  }

  @override
  void paint(Canvas canvas, Size size) {
    final shape = _shape(size);
    canvas.drawPath(shape, Paint()..color = fill);
    canvas.save();
    canvas.clipPath(shape);
    if (sweep) _paintSweep(canvas, size);
    final color = packets;
    if (color != null) _paintPackets(canvas, size, color);
    canvas.restore();
    canvas.drawPath(
      shape,
      Paint()
        ..color = border
        ..style = PaintingStyle.stroke
        ..strokeWidth = borderWidth,
    );
  }

  /// Light band crossing the layer; each layer starts later, so the band seems to pass to the next one.
  void _paintSweep(Canvas canvas, Size size) {
    final t = (flow.value + 1 - phase) % 1.0;
    final bandWidth = size.width * 0.35;
    final x = -bandWidth + t * (size.width + bandWidth * 2);
    final opacity = t < 0.15 ? t / 0.15 : (t > 0.85 ? (1 - t) / 0.15 : 1.0);
    final rect = Rect.fromLTWH(x, 0, bandWidth, size.height);
    final shader = LinearGradient(
      colors: [
        Colors.white.withValues(alpha: 0),
        Colors.white.withValues(alpha: 0.10 * opacity),
        Colors.white.withValues(alpha: 0),
      ],
    ).createShader(rect);
    canvas.drawRect(rect, Paint()..shader = shader);
  }

  /// Dashes 10 px long every 24 px running left to right along the bottom: the data passing through.
  void _paintPackets(Canvas canvas, Size size, Color color) {
    final paint = Paint()
      ..color = color.withValues(alpha: 0.75)
      ..strokeWidth = 2
      ..strokeCap = StrokeCap.round;
    final y = size.height - 5;
    final start = first ? 12.0 : point + 8;
    final end = size.width - point - 6;
    final offset = (flow.value * 2 * 48) % 24;
    for (var x = start - 24 + offset; x < end; x += 24) {
      final from = x < start ? start : x;
      final to = x + 10 > end ? end : x + 10;
      if (to > from) canvas.drawLine(Offset(from, y), Offset(to, y), paint);
    }
  }

  @override
  bool shouldRepaint(_ChevronPainter oldDelegate) =>
      oldDelegate.fill != fill ||
      oldDelegate.border != border ||
      oldDelegate.packets != packets ||
      oldDelegate.first != first ||
      oldDelegate.sweep != sweep;
}
