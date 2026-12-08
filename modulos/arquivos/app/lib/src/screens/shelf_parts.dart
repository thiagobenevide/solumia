import 'package:agent_core/agent_core.dart';
import 'package:flutter/material.dart';

import '../models.dart';

/// Black bookcase: back panel, frame and planks.
const caseBack = Color(0xFF060606);
const caseFrame = Color(0xFF151515);
const _plankTop = Color(0xFF2B2B2B);
const _plankFront = Color(0xFF141414);
const panelColor = Color(0xFF14161B);
const panelSelected = Color(0xFF262A33);
const coverWidth = 128.0;
const coverHeight = 180.0;
const slotWidth = coverWidth + 34;
const plankHeight = 16.0;
const rowHeight = coverHeight + 44 + plankHeight;

const _coverColors = [
  Color(0xFF5B3A8C),
  Color(0xFF1F4E8C),
  Color(0xFF2E6B57),
  Color(0xFF8C3B3B),
  Color(0xFF7A5A1E),
  Color(0xFF1E6F80),
  Color(0xFF6B2E5F),
  Color(0xFF3B4A8C),
];

/// Folders of articles: the colors of a desk.
const _folderColors = [
  Color(0xFFD9A441),
  Color(0xFF6D8FB3),
  Color(0xFFC46A5A),
  Color(0xFF7FA37A),
  Color(0xFF9C7FB8),
];

int _seed(String text) {
  var h = 0;
  for (final c in text.codeUnits) {
    h = (h * 31 + c) & 0x7fffffff;
  }
  return h;
}

Color coverColor(LiteratureItem i) => _coverColors[_seed(i.area.isEmpty ? i.id : '${i.area}${i.id}') % _coverColors.length];

Color _folderColor(LiteratureItem i) => _folderColors[_seed(i.area.isEmpty ? i.id : i.area) % _folderColors.length];

bool isThesis(LiteratureItem i) {
  final s = i.subtype.toLowerCase();
  return s.contains('tese') || s.contains('disserta');
}

String kindLabel(LiteratureItem i) {
  if (isThesis(i)) return 'Tese';
  return switch (i.material) {
    WorkKind.book => 'Livro',
    WorkKind.article => 'Artigo',
    WorkKind.other => 'Outro',
    null => 'A classificar',
  };
}

Color _badgeColor(LiteratureItem i) => switch (i.material) {
  WorkKind.book => const Color(0xFFE07A5F),
  WorkKind.article => const Color(0xFF4F7A6B),
  WorkKind.other => const Color(0xFF6C757D),
  null => const Color(0xFF3F3F46),
};

/// Front cover of a shelf item: a book with volume (cover = first page of the PDF), an article as a sheet
/// in a folder, other content as a grey folder.
class ShelfCover extends StatelessWidget {
  const ShelfCover({super.key, required this.item, required this.thumbnail, required this.headers, this.scale = 1});

  final LiteratureItem item;
  final Uri? thumbnail;
  final Map<String, String> headers;
  final double scale;

  @override
  Widget build(BuildContext context) {
    final w = coverWidth * scale;
    final h = coverHeight * scale;
    final isBook = item.material == WorkKind.book || item.material == null;
    return SizedBox(
      width: w + 6 * scale,
      height: h,
      child: isBook ? _book(w, h) : _folder(w, h),
    );
  }

  Widget _image({BoxFit fit = BoxFit.cover}) {
    final url = thumbnail;
    if (url == null) return const SizedBox();
    return Image(
      image: ImagemRede(url.toString(), headers: headers),
      fit: fit,
      alignment: Alignment.topCenter,
      errorBuilder: (_, _, _) => const SizedBox(),
    );
  }

  Widget _book(double w, double h) {
    final color = coverColor(item);
    final radius = BorderRadius.only(
      topLeft: Radius.circular(2 * scale),
      bottomLeft: Radius.circular(2 * scale),
      topRight: Radius.circular(6 * scale),
      bottomRight: Radius.circular(6 * scale),
    );
    return Stack(
      children: [
        // the pages, seen from the side
        Positioned(
          left: 6 * scale,
          top: 3 * scale,
          bottom: 1 * scale,
          width: w,
          child: DecoratedBox(
            decoration: BoxDecoration(
              borderRadius: radius,
              gradient: const LinearGradient(colors: [Color(0xFFD8D2C2), Color(0xFFF3EEE2), Color(0xFFCFC8B6)]),
            ),
          ),
        ),
        Positioned(
          left: 0,
          top: 0,
          width: w,
          height: h,
          child: DecoratedBox(
            decoration: BoxDecoration(
              borderRadius: radius,
              gradient: LinearGradient(
                begin: Alignment.topLeft,
                end: Alignment.bottomRight,
                colors: [Color.lerp(color, Colors.white, 0.12)!, Color.lerp(color, Colors.black, 0.35)!],
              ),
              boxShadow: const [BoxShadow(color: Colors.black, blurRadius: 10, offset: Offset(2, 6))],
            ),
            child: ClipRRect(
              borderRadius: radius,
              child: Stack(
                fit: StackFit.expand,
                children: [
                  _coverTitle(Colors.white, 15),
                  _image(),
                  // spine shadow and hinge highlight
                  Positioned(
                    left: 0,
                    top: 0,
                    bottom: 0,
                    width: 12 * scale,
                    child: const DecoratedBox(
                      decoration: BoxDecoration(
                        gradient: LinearGradient(colors: [Colors.black54, Colors.transparent]),
                      ),
                    ),
                  ),
                  Positioned(
                    left: 12 * scale,
                    top: 0,
                    bottom: 0,
                    width: 1,
                    child: const ColoredBox(color: Colors.white24),
                  ),
                  // gloss
                  const DecoratedBox(
                    decoration: BoxDecoration(
                      gradient: LinearGradient(
                        begin: Alignment.topLeft,
                        end: Alignment.bottomRight,
                        colors: [Color(0x22FFFFFF), Colors.transparent, Color(0x33000000)],
                        stops: [0, 0.5, 1],
                      ),
                    ),
                  ),
                  _badges(),
                ],
              ),
            ),
          ),
        ),
      ],
    );
  }

  Widget _folder(double w, double h) {
    final folder = item.material == WorkKind.other ? const Color(0xFF7D8590) : _folderColor(item);
    final tab = 16.0 * scale;
    return Stack(
      children: [
        // back of the folder with its tab
        Positioned(
          left: 0,
          top: 0,
          width: w * 0.45,
          height: tab + 6,
          child: DecoratedBox(
            decoration: BoxDecoration(
              color: Color.lerp(folder, Colors.black, 0.15),
              borderRadius: BorderRadius.vertical(top: Radius.circular(5 * scale)),
            ),
          ),
        ),
        Positioned(
          left: 0,
          top: tab,
          width: w,
          bottom: 0,
          child: DecoratedBox(
            decoration: BoxDecoration(
              color: Color.lerp(folder, Colors.black, 0.15),
              borderRadius: BorderRadius.circular(5 * scale),
              boxShadow: const [BoxShadow(color: Colors.black, blurRadius: 10, offset: Offset(2, 6))],
            ),
          ),
        ),
        // the paper sheet, with a folded corner
        Positioned(
          left: 8 * scale,
          right: 8 * scale + 6 * scale,
          top: tab - 8 * scale,
          bottom: 8 * scale,
          child: ClipPath(
            clipper: _DogEar(14 * scale),
            child: ColoredBox(
              color: const Color(0xFFF6F3EC),
              child: Stack(
                fit: StackFit.expand,
                children: [
                  Opacity(opacity: 0.35, child: _image()),
                  const DecoratedBox(
                    decoration: BoxDecoration(
                      gradient: LinearGradient(
                        begin: Alignment.topCenter,
                        end: Alignment.bottomCenter,
                        colors: [Color(0xF2F6F3EC), Color(0x99F6F3EC)],
                      ),
                    ),
                  ),
                  _coverTitle(const Color(0xFF1E1E1E), 13),
                ],
              ),
            ),
          ),
        ),
        Positioned(
          right: 8 * scale + 6 * scale,
          top: tab - 8 * scale,
          width: 14 * scale,
          height: 14 * scale,
          child: const CustomPaint(painter: _FoldPainter()),
        ),
        // front flap of the folder
        Positioned(
          left: 0,
          width: w,
          bottom: 0,
          height: h * 0.3,
          child: DecoratedBox(
            decoration: BoxDecoration(
              gradient: LinearGradient(
                begin: Alignment.topCenter,
                end: Alignment.bottomCenter,
                colors: [Color.lerp(folder, Colors.white, 0.08)!, folder],
              ),
              borderRadius: BorderRadius.vertical(bottom: Radius.circular(5 * scale), top: Radius.circular(3 * scale)),
            ),
            child: _badges(),
          ),
        ),
      ],
    );
  }

  Widget _coverTitle(Color ink, double size) => Padding(
    padding: EdgeInsets.fromLTRB(18 * scale, 14 * scale, 10 * scale, 36 * scale),
    child: Align(
      alignment: Alignment.topLeft,
      child: Text(
        item.title,
        maxLines: 5,
        overflow: TextOverflow.ellipsis,
        style: TextStyle(color: ink, fontSize: size * scale, fontWeight: FontWeight.w700, height: 1.2),
      ),
    ),
  );

  Widget _badges() => Padding(
    padding: EdgeInsets.all(8 * scale),
    child: Align(
      alignment: Alignment.bottomCenter,
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        crossAxisAlignment: CrossAxisAlignment.end,
        children: [
          Container(
            padding: EdgeInsets.symmetric(horizontal: 6 * scale, vertical: 2 * scale),
            decoration: BoxDecoration(color: _badgeColor(item), borderRadius: BorderRadius.circular(4 * scale)),
            child: Text(kindLabel(item), style: TextStyle(color: Colors.white, fontSize: 10.5 * scale, fontWeight: FontWeight.w600)),
          ),
          Container(
            padding: EdgeInsets.all(2 * scale),
            decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(3 * scale)),
            child: Icon(
              item.fileId == null ? Icons.bookmark_border : Icons.picture_as_pdf,
              size: 14 * scale,
              color: item.fileId == null ? const Color(0xFF555555) : const Color(0xFFD32F2F),
            ),
          ),
        ],
      ),
    ),
  );
}

class _DogEar extends CustomClipper<Path> {
  const _DogEar(this.size);

  final double size;

  @override
  Path getClip(Size s) => Path()
    ..moveTo(0, 0)
    ..lineTo(s.width - size, 0)
    ..lineTo(s.width, size)
    ..lineTo(s.width, s.height)
    ..lineTo(0, s.height)
    ..close();

  @override
  bool shouldReclip(_DogEar old) => old.size != size;
}

class _FoldPainter extends CustomPainter {
  const _FoldPainter();

  @override
  void paint(Canvas canvas, Size s) {
    final path = Path()
      ..moveTo(0, 0)
      ..lineTo(0, s.height)
      ..lineTo(s.width, s.height)
      ..close();
    canvas.drawPath(path, Paint()..color = const Color(0xFFD6D0C2));
  }

  @override
  bool shouldRepaint(_FoldPainter old) => false;
}

/// The back of one compartment: darker at the top, a soft light falling on the books from above.
class ShelfBackdrop extends StatelessWidget {
  const ShelfBackdrop({super.key});

  @override
  Widget build(BuildContext context) => const DecoratedBox(
    decoration: BoxDecoration(
      gradient: RadialGradient(
        center: Alignment(0, -1.4),
        radius: 1.6,
        colors: [Color(0xFF1A1A1A), Color(0xFF0B0B0B), caseBack],
        stops: [0, 0.55, 1],
      ),
    ),
  );
}

/// A black plank: top face, front edge with a highlight and the shadow it casts.
class ShelfPlank extends StatelessWidget {
  const ShelfPlank({super.key});

  @override
  Widget build(BuildContext context) => Column(
    mainAxisSize: MainAxisSize.min,
    children: [
      Container(
        height: 6,
        decoration: const BoxDecoration(
          gradient: LinearGradient(colors: [Color(0xFF1C1C1C), _plankTop, Color(0xFF1C1C1C)]),
        ),
      ),
      Container(
        height: plankHeight - 6,
        decoration: const BoxDecoration(
          color: _plankFront,
          border: Border(top: BorderSide(color: Color(0xFF3A3A3A))),
          boxShadow: [BoxShadow(color: Colors.black, blurRadius: 14, offset: Offset(0, 10))],
        ),
      ),
    ],
  );
}

/// One entry of the left panel.
class SideEntry extends StatelessWidget {
  const SideEntry({
    super.key,
    required this.icon,
    required this.label,
    required this.selected,
    required this.onTap,
    this.count,
  });

  final IconData icon;
  final String label;
  final bool selected;
  final VoidCallback onTap;
  final int? count;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 1),
    child: Material(
      color: selected ? panelSelected : Colors.transparent,
      borderRadius: BorderRadius.circular(8),
      child: InkWell(
        borderRadius: BorderRadius.circular(8),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
          child: Row(
            spacing: 10,
            children: [
              Icon(icon, size: 19, color: selected ? Colors.white : Colors.white70),
              Expanded(
                child: Text(
                  label,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(color: selected ? Colors.white : Colors.white70, fontSize: 14),
                ),
              ),
              if (count != null) Text('$count', style: const TextStyle(color: Colors.white38, fontSize: 12)),
            ],
          ),
        ),
      ),
    ),
  );
}

class SideHeader extends StatelessWidget {
  const SideHeader(this.text, {super.key});

  final String text;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.fromLTRB(18, 16, 12, 6),
    child: Text(text, style: const TextStyle(color: Colors.white54, fontSize: 13, fontWeight: FontWeight.w600)),
  );
}
