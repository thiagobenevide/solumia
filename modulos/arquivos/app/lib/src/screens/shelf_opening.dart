import 'dart:math' as math;

import 'package:agent_core/agent_core.dart';
import 'package:flutter/material.dart';

import '../models.dart';

const _bookDuration = Duration(milliseconds: 2400);
const _articleDuration = Duration(milliseconds: 2000);
const _paper = Color(0xFFF7F4EC);
const _paperBack = Color(0xFFE9E3D5);
const _ink = Color(0xFF1E1E1E);

/// Plays the opening over the shelf and returns when it ends (a tap skips it):
/// - book: leaves the shelf in an arc, settles in the middle, the cover opens on its hinge with a few pages
///   riffling behind it, and the title page shows;
/// - article (and other content): the sheet rises out of the folder and its title page is turned like paper,
///   showing the real first page underneath.
/// [from] is the cover's rectangle on the screen. [onOpen] opens the reader while the work is still open on
/// the screen; the scene then dissolves over it, so there is no cut between the shelf and the reader. With
/// reduced motion, only [onOpen] runs.
Future<void> playOpening(
  BuildContext context, {
  required LiteratureItem item,
  required Rect from,
  required Color color,
  required Uri? thumbnail,
  required Map<String, String> headers,
  required VoidCallback onOpen,
}) async {
  if (MediaQuery.of(context).disableAnimations) return onOpen();
  await showGeneralDialog<void>(
    context: context,
    useRootNavigator: true,
    barrierColor: Colors.transparent,
    barrierDismissible: false,
    transitionDuration: Duration.zero,
    pageBuilder: (_, _, _) => ShelfOpening(
      item: item,
      from: from,
      color: color,
      thumbnail: thumbnail,
      headers: headers,
      onOpen: onOpen,
    ),
  );
}

/// Moment (0–1) when the reader is opened under the scene: the work is fully open.
const _openAtBook = 0.93;
const _openAtArticle = 0.93;

/// After the scene ends, time for the reader to build before the dissolve.
const _readerSettle = Duration(milliseconds: 300);
const _dissolve = Duration(milliseconds: 320);

double _phase(double t, double start, double end) => ((t - start) / (end - start)).clamp(0.0, 1.0);

/// Point on the quadratic curve p0 → p2 bent toward [control].
Offset _arc(Offset p0, Offset control, Offset p2, double t) {
  final a = Offset.lerp(p0, control, t)!;
  final b = Offset.lerp(control, p2, t)!;
  return Offset.lerp(a, b, t)!;
}

/// The opening scene (public for the tests, which freeze it at a given moment with [at]).
class ShelfOpening extends StatefulWidget {
  const ShelfOpening({
    super.key,
    required this.item,
    required this.from,
    required this.color,
    required this.thumbnail,
    required this.headers,
    this.onOpen,
    this.at,
  });

  final LiteratureItem item;
  final Rect from;
  final Color color;
  final Uri? thumbnail;
  final Map<String, String> headers;
  final VoidCallback? onOpen;

  /// Fixed moment (0–1) instead of playing.
  final double? at;

  @override
  State<ShelfOpening> createState() => _ShelfOpeningState();
}

class _ShelfOpeningState extends State<ShelfOpening> with TickerProviderStateMixin {
  late final AnimationController _c;
  late final AnimationController _fade = AnimationController(vsync: this, duration: _dissolve);
  bool _opened = false;
  bool _closing = false;

  bool get _isBook => widget.item.material == WorkKind.book;

  double get _openAt => _isBook ? _openAtBook : _openAtArticle;

  @override
  void initState() {
    super.initState();
    _c = AnimationController(vsync: this, duration: _isBook ? _bookDuration : _articleDuration);
    final at = widget.at;
    if (at != null) {
      _c.value = at;
      return;
    }
    _c.addListener(_tick);
    _c.addStatusListener(_onStatus);
    _fade.addStatusListener(_onFaded);
    _c.forward();
  }

  void _tick() {
    if (_c.value >= _openAt) _openReader();
  }

  /// The reader opens under the scene (a tab, or a page on the phone).
  void _openReader() {
    if (_opened) return;
    _opened = true;
    widget.onOpen?.call();
  }

  void _onStatus(AnimationStatus s) {
    if (s == AnimationStatus.completed) _finish();
  }

  /// Opens the reader if it was not yet, waits for it to build and dissolves the scene over it.
  Future<void> _finish() async {
    if (_closing || widget.at != null) return;
    _closing = true;
    _c.stop();
    _openReader();
    await Future<void>.delayed(_readerSettle);
    if (mounted) _fade.forward();
  }

  void _onFaded(AnimationStatus s) {
    if (s != AnimationStatus.completed || !mounted) return;
    // removes this scene only: on the phone the reader was pushed on top of it
    final route = ModalRoute.of(context);
    if (route != null && route.isActive) Navigator.of(context).removeRoute(route);
  }

  @override
  void dispose() {
    _c.dispose();
    _fade.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final size = MediaQuery.sizeOf(context);
    return GestureDetector(
      behavior: HitTestBehavior.opaque,
      onTap: _finish,
      child: AnimatedBuilder(
        animation: Listenable.merge([_c, _fade]),
        builder: (context, _) {
          final t = _c.value;
          // the room darkens while the work comes forward; at the end everything dissolves over the reader
          final left = 1 - Curves.easeInOut.transform(_fade.value);
          // fully dark once the page fills the screen, like the reader's background
          final room = Curves.easeOut.transform(_phase(t, 0, 0.25)) * 0.78;
          final dim = (room + (1 - room) * _phase(t, 0.7, 0.9)) * left;
          return Stack(
            children: [
              Positioned.fill(child: ColoredBox(color: Colors.black.withValues(alpha: dim))),
              Positioned.fill(
                child: Opacity(opacity: left, child: _isBook ? _book(size, t) : _article(size, t)),
              ),
            ],
          );
        },
      ),
    );
  }

  // --- shared pieces ---

  Widget _firstPage() {
    final url = widget.thumbnail;
    if (url == null) return const ColoredBox(color: _paper);
    return ColoredBox(
      color: _paper,
      child: Image(
        image: ImagemRede(url.toString(), headers: widget.headers),
        fit: BoxFit.cover,
        alignment: Alignment.topCenter,
        errorBuilder: (_, _, _) => const SizedBox(),
      ),
    );
  }

  String get _kindLabel => switch (widget.item.material) {
    WorkKind.book => 'LIVRO',
    WorkKind.article => 'ARTIGO CIENTÍFICO',
    WorkKind.other => 'DOCUMENTO',
    null => 'MATERIAL',
  };

  /// A printed title page: what the work is, title, authors, year and area, then a few text lines.
  Widget _titlePage(double scale) {
    final i = widget.item;
    final header = [_kindLabel, if (i.subtype.isNotEmpty) i.subtype.toUpperCase()].join(' · ');
    final lines = <Widget>[];
    for (var k = 0; k < 7; k++) {
      lines.add(
        Container(
          height: 4 * scale,
          margin: EdgeInsets.only(top: 9 * scale, right: (k % 3 == 2 ? 60 : 0) * scale),
          color: const Color(0x1A000000),
        ),
      );
    }
    return ColoredBox(
      color: _paper,
      child: Padding(
        padding: EdgeInsets.fromLTRB(28 * scale, 32 * scale, 28 * scale, 24 * scale),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              header,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(color: widget.color, fontSize: 10 * scale, letterSpacing: 1.4, fontWeight: FontWeight.w700),
            ),
            SizedBox(height: 14 * scale),
            Text(
              i.title,
              maxLines: 4,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(color: _ink, fontSize: 22 * scale, height: 1.2, fontWeight: FontWeight.w700, fontFamily: 'serif'),
            ),
            SizedBox(height: 12 * scale),
            if (i.authors.isNotEmpty)
              Text(
                i.authors,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(color: const Color(0xFF555555), fontSize: 12 * scale),
              ),
            if (i.year != null || i.area.isNotEmpty)
              Padding(
                padding: EdgeInsets.only(top: 4 * scale),
                child: Text(
                  [if (i.year != null) '${i.year}', if (i.area.isNotEmpty) i.area].join(' · '),
                  style: TextStyle(color: const Color(0xFF777777), fontSize: 11 * scale),
                ),
              ),
            SizedBox(height: 18 * scale),
            Container(height: 2 * scale, width: 48 * scale, color: widget.color),
            ...lines,
          ],
        ),
      ),
    );
  }

  Widget _shadowed(Widget child, {double lift = 1}) => DecoratedBox(
    decoration: BoxDecoration(
      boxShadow: [
        BoxShadow(color: Colors.black.withValues(alpha: 0.6), blurRadius: 14 + 26 * lift, offset: Offset(0, 6 + 16 * lift)),
      ],
    ),
    child: child,
  );

  /// Moves and scales the scene so that [page] comes forward until it fills the screen's height, centered
  /// ([z] 0 = as is, 1 = full screen), like the reader showing the PDF.
  Matrix4 _camera(Size size, Rect page, double z) {
    final k = 1 + (size.height * 0.98 / page.height - 1) * z;
    final target = Offset.lerp(page.center, size.center(Offset.zero), z)!;
    return Matrix4.identity()
      ..translateByDouble(target.dx, target.dy, 0, 1)
      ..scaleByDouble(k, k, 1, 1)
      ..translateByDouble(-page.center.dx, -page.center.dy, 0, 1);
  }

  // --- book ---

  /// 0–26% flies out of the shelf in an arc, turning a little in 3D; 24–36% settles; 36–68% the cover opens on
  /// its hinge (the book slides so the open spread ends centered) with pages riffling; 68–95% the book comes
  /// forward until the PDF's first page fills the screen, and the reader opens under it.
  Widget _book(Size size, double t) {
    // the open spread (two pages) takes almost the whole screen
    var h = size.height * 0.84;
    if (h * 0.7 * 2 > size.width * 0.9) h = size.width * 0.9 / 2 / 0.7;
    final w = h * 0.7;
    final center = size.center(Offset.zero);
    final fly = Curves.easeInOutCubic.transform(_phase(t, 0, 0.26));
    final settle = Curves.easeOutBack.transform(_phase(t, 0.24, 0.36));
    final open = Curves.easeInOutCubic.transform(_phase(t, 0.36, 0.68));
    final zoom = Curves.easeInOutCubic.transform(_phase(t, 0.68, 0.95));

    if (open == 0) {
      final control = Offset(widget.from.center.dx, math.min(widget.from.top, center.dy - h / 2) - 60);
      final c = _arc(widget.from.center, control, center, fly);
      final bw = widget.from.width + (w - widget.from.width) * fly;
      final bh = widget.from.height + (h - widget.from.height) * fly;
      final turn = math.sin(fly * math.pi) * 0.55 * (1 - settle);
      final tilt = (1 - fly) * -0.08 + math.sin(settle * math.pi) * 0.02;
      return Stack(
        children: [
          Positioned.fromRect(
            rect: Rect.fromCenter(center: c, width: bw, height: bh),
            child: Transform(
              alignment: Alignment.center,
              transform: Matrix4.identity()
                ..setEntry(3, 2, 0.0012)
                ..rotateY(-turn)
                ..rotateZ(tilt),
              child: _shadowed(_closedBook(), lift: fly),
            ),
          ),
        ],
      );
    }

    final left = center.dx - w / 2 + (w / 2) * open;
    final rect = Rect.fromLTWH(left, center.dy - h / 2, w, h);
    final angle = -math.pi * open;
    final pages = <Widget>[];
    for (var k = 2; k >= 0; k--) {
      final p = Curves.easeInOutCubic.transform(_phase(t, 0.4 + 0.04 * k, 0.7));
      if (p > 0) pages.add(_turning(rect, -math.pi * p, _innerPage(p)));
    }
    final Widget cover;
    if (angle > -math.pi / 2) {
      cover = _coverFront(open);
    } else {
      cover = _coverInside();
    }
    // the right page: the PDF's first page (or a title page), under everything that turns
    final Widget page;
    if (widget.thumbnail != null) {
      page = _firstPage();
    } else {
      page = _titlePage(h / 520);
    }
    return Transform(
      transform: _camera(size, rect, zoom),
      child: Stack(
        children: [
          Positioned.fromRect(rect: rect, child: _shadowed(page)),
          // gutter shade along the spine
          Positioned(
            left: rect.left,
            top: rect.top,
            width: 26,
            height: h,
            child: const DecoratedBox(
              decoration: BoxDecoration(gradient: LinearGradient(colors: [Color(0x55000000), Colors.transparent])),
            ),
          ),
          ...pages,
          _turning(rect, angle, cover),
        ],
      ),
    );
  }

  /// A leaf hinged on [rect]'s left edge, turned by [angle] (0 = closed on the right, -π = open on the left).
  Widget _turning(Rect rect, double angle, Widget face) => Positioned.fromRect(
    rect: rect,
    child: Transform(
      alignment: Alignment.centerLeft,
      transform: Matrix4.identity()
        ..setEntry(3, 2, 0.0011)
        ..rotateY(angle),
      child: face,
    ),
  );

  Widget _closedBook() => Stack(
    clipBehavior: Clip.none,
    fit: StackFit.expand,
    children: [
      // page block seen on the right edge
      const Positioned(
        right: -6,
        top: 4,
        bottom: 2,
        width: 12,
        child: DecoratedBox(
          decoration: BoxDecoration(
            gradient: LinearGradient(colors: [Color(0xFFCFC8B6), Color(0xFFF3EEE2), Color(0xFFD8D2C2)]),
          ),
        ),
      ),
      _coverFront(0),
    ],
  );

  Widget _coverFront(double open) {
    final shade = math.sin(open * math.pi) * 0.45;
    return ClipRRect(
      borderRadius: const BorderRadius.horizontal(right: Radius.circular(6), left: Radius.circular(2)),
      child: Stack(
        fit: StackFit.expand,
        children: [
          DecoratedBox(
            decoration: BoxDecoration(
              gradient: LinearGradient(
                begin: Alignment.topLeft,
                end: Alignment.bottomRight,
                colors: [Color.lerp(widget.color, Colors.white, 0.12)!, Color.lerp(widget.color, Colors.black, 0.35)!],
              ),
            ),
            child: Padding(
              padding: const EdgeInsets.all(26),
              child: Text(
                widget.item.title,
                maxLines: 6,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(color: Colors.white, fontSize: 24, fontWeight: FontWeight.w700, height: 1.25),
              ),
            ),
          ),
          if (widget.thumbnail != null) _firstPage(),
          const Positioned(
            left: 0,
            top: 0,
            bottom: 0,
            width: 18,
            child: DecoratedBox(
              decoration: BoxDecoration(gradient: LinearGradient(colors: [Colors.black54, Colors.transparent])),
            ),
          ),
          const DecoratedBox(
            decoration: BoxDecoration(
              gradient: LinearGradient(
                begin: Alignment.topLeft,
                end: Alignment.bottomRight,
                colors: [Color(0x26FFFFFF), Colors.transparent, Color(0x33000000)],
              ),
            ),
          ),
          // light falls off as the cover turns away
          ColoredBox(color: Colors.black.withValues(alpha: shade)),
        ],
      ),
    );
  }

  /// Inside of the cover (the endpaper), seen once the cover passes 90°.
  Widget _coverInside() => DecoratedBox(
    decoration: BoxDecoration(
      borderRadius: const BorderRadius.horizontal(left: Radius.circular(6), right: Radius.circular(2)),
      gradient: LinearGradient(
        colors: [Color.lerp(widget.color, Colors.white, 0.55)!, Color.lerp(widget.color, Colors.white, 0.72)!],
      ),
    ),
  );

  /// A riffling leaf: paper, a little darker while it stands upright.
  Widget _innerPage(double p) => ColoredBox(color: Color.lerp(_paper, _paperBack, math.sin(p * math.pi))!);

  // --- article ---

  /// 0–10% the sheet slides up out of the folder; 6–30% it comes to the middle; 32–70% the title page is turned
  /// from the right edge (the fold runs to the left, the back of the paper shows, the page below gets the
  /// shadow); 70–95% the first page comes forward until it fills the screen, and the reader opens under it.
  Widget _article(Size size, double t) {
    var h = size.height * 0.88;
    if (h * 0.72 > size.width * 0.8) h = size.width * 0.8 / 0.72;
    final w = h * 0.72;
    final center = size.center(Offset.zero);
    final out = Curves.easeOutCubic.transform(_phase(t, 0, 0.1));
    final fly = Curves.easeInOutCubic.transform(_phase(t, 0.06, 0.3));
    final turn = Curves.easeInOutSine.transform(_phase(t, 0.32, 0.7));
    final zoom = Curves.easeInOutCubic.transform(_phase(t, 0.7, 0.95));

    final start = widget.from.shift(Offset(0, -widget.from.height * 0.35 * out));
    final control = Offset(start.center.dx, math.min(start.top, center.dy - h / 2) - 40);
    final c = _arc(start.center, control, center, fly);
    final rect = Rect.fromCenter(
      center: c,
      width: start.width + (w - start.width) * fly,
      height: start.height + (h - start.height) * fly,
    );
    final scale = rect.height / 600;
    return Transform(
      transform: _camera(size, rect, zoom),
      child: Stack(
        children: [
          Positioned.fromRect(
            rect: rect,
            child: Transform.rotate(
              angle: (1 - fly) * -0.07,
              child: _shadowed(_pageTurn(rect.size, turn, scale), lift: fly),
            ),
          ),
        ],
      ),
    );
  }

  /// The title page turned by [turn] (0 = flat, 1 = turned past the left edge) over the real first page.
  Widget _pageTurn(Size s, double turn, double scale) {
    final fold = s.width * (1 - turn);
    final flap = s.width - fold;
    final curl = math.sin(turn * math.pi);
    return Stack(
      clipBehavior: Clip.none,
      children: [
        Positioned.fill(child: _firstPage()),
        // the title page, cut at the fold
        Positioned.fill(child: ClipRect(clipper: _Until(fold), child: _titlePage(scale))),
        // shadow the lifted flap casts on the page below, right of the fold
        if (turn > 0 && turn < 1)
          Positioned(
            left: fold,
            top: 0,
            bottom: 0,
            width: math.min(46 * curl + 6, s.width - fold),
            child: DecoratedBox(
              decoration: BoxDecoration(
                gradient: LinearGradient(colors: [Colors.black.withValues(alpha: 0.35 * curl), Colors.transparent]),
              ),
            ),
          ),
        // the back of the paper, folded over to the left of the fold, slightly curled
        if (turn > 0 && turn < 1)
          Positioned(
            left: fold - flap,
            top: 0,
            bottom: 0,
            width: flap,
            child: Transform(
              alignment: Alignment.centerRight,
              transform: Matrix4.identity()
                ..setEntry(3, 2, 0.0015)
                ..rotateY(-0.35 * curl)
                ..setEntry(1, 0, -0.04 * curl),
              child: DecoratedBox(
                decoration: BoxDecoration(
                  gradient: LinearGradient(
                    colors: [_paperBack, Color.lerp(_paperBack, Colors.white, 0.7)!, const Color(0xFFD9D2C2)],
                    stops: const [0, 0.82, 1],
                  ),
                  boxShadow: [
                    BoxShadow(color: Colors.black.withValues(alpha: 0.3 * curl), blurRadius: 12, offset: const Offset(-4, 4)),
                  ],
                ),
              ),
            ),
          ),
      ],
    );
  }
}

/// Keeps what is left of [x].
class _Until extends CustomClipper<Rect> {
  const _Until(this.x);

  final double x;

  @override
  Rect getClip(Size size) => Rect.fromLTWH(0, 0, x.clamp(0, size.width), size.height);

  @override
  bool shouldReclip(_Until old) => old.x != x;
}
