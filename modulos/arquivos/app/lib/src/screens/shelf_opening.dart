import 'dart:math' as math;

import 'package:agent_core/agent_core.dart';
import 'package:flutter/material.dart';

import '../models.dart';

const _bookDuration = Duration(milliseconds: 1500);
const _pageDuration = Duration(milliseconds: 1300);

/// Plays the opening over the shelf and returns when it ends: a book slides out of the shelf, turns to
/// the cover and opens; an article (or other content) comes up as a sheet and has its first page turned.
/// [from] is the spine's rectangle on the screen. With reduced motion, it does nothing.
Future<void> playOpening(
  BuildContext context, {
  required LiteratureItem item,
  required Rect from,
  required Color color,
  required Uri? thumbnail,
  required Map<String, String> headers,
}) async {
  if (MediaQuery.of(context).disableAnimations) return;
  await showGeneralDialog<void>(
    context: context,
    barrierColor: Colors.black54,
    barrierDismissible: false,
    transitionDuration: Duration.zero,
    pageBuilder: (_, _, _) => _Opening(item: item, from: from, color: color, thumbnail: thumbnail, headers: headers),
  );
}

class _Opening extends StatefulWidget {
  const _Opening({
    required this.item,
    required this.from,
    required this.color,
    required this.thumbnail,
    required this.headers,
  });

  final LiteratureItem item;
  final Rect from;
  final Color color;
  final Uri? thumbnail;
  final Map<String, String> headers;

  @override
  State<_Opening> createState() => _OpeningState();
}

class _OpeningState extends State<_Opening> with SingleTickerProviderStateMixin {
  late final AnimationController _c;

  bool get _isBook => widget.item.material == WorkKind.book;

  @override
  void initState() {
    super.initState();
    _c = AnimationController(vsync: this, duration: _isBook ? _bookDuration : _pageDuration);
    _c.addStatusListener(_onStatus);
    _c.forward();
  }

  void _onStatus(AnimationStatus s) {
    if (s == AnimationStatus.completed && mounted) Navigator.of(context).pop();
  }

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  Widget _firstPage() {
    final url = widget.thumbnail;
    if (url == null) return const ColoredBox(color: Color(0xFFF7F4EC));
    return ColoredBox(
      color: const Color(0xFFF7F4EC),
      child: Image(
        image: ImagemRede(url.toString(), headers: widget.headers),
        fit: BoxFit.cover,
        alignment: Alignment.topCenter,
        errorBuilder: (_, _, _) => const SizedBox(),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final size = MediaQuery.sizeOf(context);
    final pageH = math.min(size.height * 0.7, 520.0);
    final target = Rect.fromCenter(center: size.center(Offset.zero), width: pageH * 0.7, height: pageH);
    return AnimatedBuilder(
      animation: _c,
      builder: (context, _) {
        final child = _isBook ? _book(target) : _sheet(target);
        return Stack(children: [child]);
      },
    );
  }

  /// Book: 0–35% pulls out of the shelf (spine grows to the center), 35–55% turns to show the cover,
  /// 55–100% the cover opens around the left edge and reveals the first page.
  Widget _book(Rect target) {
    final pull = Curves.easeOutCubic.transform((_c.value / 0.35).clamp(0, 1));
    final turn = Curves.easeInOut.transform(((_c.value - 0.35) / 0.2).clamp(0, 1));
    final open = Curves.easeInOutCubic.transform(((_c.value - 0.55) / 0.45).clamp(0, 1));
    final spineRect = Rect.fromCenter(center: target.center, width: widget.from.width * 1.6, height: target.height);
    final r = Rect.lerp(widget.from, spineRect, pull)!;
    if (turn < 1) {
      // the spine rotates to become the cover
      final w = r.width + (target.width - r.width) * turn;
      return Positioned.fromRect(
        rect: Rect.fromCenter(center: r.center, width: w, height: r.height),
        child: Transform(
          alignment: Alignment.center,
          transform: Matrix4.identity()
            ..setEntry(3, 2, 0.0015)
            ..rotateY((1 - turn) * math.pi / 2.4),
          child: _cover(),
        ),
      );
    }
    return Positioned.fromRect(
      rect: target,
      child: Stack(
        fit: StackFit.expand,
        children: [
          _pageShadow(_firstPage()),
          Transform(
            alignment: Alignment.centerLeft,
            transform: Matrix4.identity()
              ..setEntry(3, 2, 0.0012)
              ..rotateY(-open * math.pi * 0.95),
            child: open < 0.5 ? _cover() : _coverInside(),
          ),
        ],
      ),
    );
  }

  /// Article: 0–40% the sheet comes up from the shelf, 40–100% the first page turns like paper.
  Widget _sheet(Rect target) {
    final rise = Curves.easeOutCubic.transform((_c.value / 0.4).clamp(0, 1));
    final turn = Curves.easeInOutSine.transform(((_c.value - 0.4) / 0.6).clamp(0, 1));
    final r = Rect.lerp(widget.from, target, rise)!;
    return Positioned.fromRect(
      rect: r,
      child: Stack(
        fit: StackFit.expand,
        children: [
          _pageShadow(_firstPage()),
          if (turn > 0)
            Transform(
              alignment: Alignment.centerLeft,
              transform: Matrix4.identity()
                ..setEntry(3, 2, 0.001)
                ..rotateY(-turn * math.pi)
                ..rotateZ(math.sin(turn * math.pi) * -0.04),
              child: turn < 0.5 ? _pageShadow(_firstPage()) : _paperBack(),
            )
          else
            _pageShadow(_firstPage()),
        ],
      ),
    );
  }

  Widget _pageShadow(Widget child) => DecoratedBox(
    decoration: const BoxDecoration(
      boxShadow: [BoxShadow(color: Colors.black87, blurRadius: 24, offset: Offset(0, 10))],
    ),
    child: ClipRRect(borderRadius: BorderRadius.circular(3), child: child),
  );

  Widget _paperBack() => const DecoratedBox(
    decoration: BoxDecoration(
      gradient: LinearGradient(colors: [Color(0xFFE9E4D6), Color(0xFFFFFDF7)]),
    ),
  );

  Widget _cover() => DecoratedBox(
    decoration: BoxDecoration(
      color: widget.color,
      borderRadius: BorderRadius.circular(4),
      gradient: LinearGradient(colors: [Color.lerp(widget.color, Colors.black, 0.35)!, widget.color]),
      boxShadow: const [BoxShadow(color: Colors.black87, blurRadius: 24, offset: Offset(0, 10))],
    ),
    child: Padding(
      padding: const EdgeInsets.all(20),
      child: Center(
        child: Text(
          widget.item.title,
          textAlign: TextAlign.center,
          maxLines: 6,
          overflow: TextOverflow.ellipsis,
          style: const TextStyle(color: Colors.white, fontSize: 20, fontWeight: FontWeight.w600, height: 1.3),
        ),
      ),
    ),
  );

  Widget _coverInside() => DecoratedBox(
    decoration: BoxDecoration(
      color: Color.lerp(widget.color, Colors.white, 0.75),
      borderRadius: BorderRadius.circular(4),
    ),
  );
}
