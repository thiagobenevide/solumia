import 'dart:async';

import 'package:agent_core/agent_core.dart';
import 'package:flutter/material.dart';

import '../files_api.dart';
import '../models.dart';
import 'highlight_actions.dart';
import 'library_screen.dart';
import 'shelf_opening.dart';

/// The shelf is black so the spines stand out.
const shelfBackground = Color(0xFF070707);
const _plankTop = Color(0xFF2A2A2A);
const _plankBottom = Color(0xFF111111);
const _rowHeight = 196.0;
const _plankHeight = 14.0;
const _spineGap = 3.0;

/// Book spines: deep colors that read on black.
const _bookColors = [
  Color(0xFF8E2A2A),
  Color(0xFF1F4E79),
  Color(0xFF2E6B47),
  Color(0xFF9A6B1E),
  Color(0xFF5B2C6F),
  Color(0xFF1E6F73),
  Color(0xFF7A3B1F),
  Color(0xFF3B4A8C),
];

/// Article spines are paper; the band on top marks the area.
const _paper = Color(0xFFEDE8DA);
const _otherColors = [Color(0xFF5E6672), Color(0xFF4F5B66), Color(0xFF6B6259)];

/// Stable number per item (same size and color on every load).
int _seed(String id) {
  var h = 0;
  for (final c in id.codeUnits) {
    h = (h * 31 + c) & 0x7fffffff;
  }
  return h;
}

Color spineColor(LiteratureItem i) {
  final s = _seed(i.area.isEmpty ? i.id : i.area);
  return switch (i.material) {
    WorkKind.book => _bookColors[s % _bookColors.length],
    WorkKind.article => _paper,
    WorkKind.other => _otherColors[s % _otherColors.length],
    null => const Color(0xFF3A3A3A),
  };
}

Color _bandColor(LiteratureItem i) => _bookColors[_seed(i.area.isEmpty ? i.id : i.area) % _bookColors.length];

double _spineWidth(LiteratureItem i) {
  final s = _seed(i.id);
  return switch (i.material) {
    WorkKind.book => 34.0 + s % 16,
    WorkKind.article => 18.0 + s % 6,
    WorkKind.other => 24.0 + s % 8,
    null => 24.0,
  };
}

double _spineHeight(LiteratureItem i) {
  final s = _seed('${i.id}h');
  return switch (i.material) {
    WorkKind.book => 150.0 + s % 30,
    WorkKind.article => 140.0 + s % 10,
    WorkKind.other => 128.0 + s % 24,
    null => 132.0,
  };
}

/// Filter "not classified yet" next to the three materials.
const _unclassified = 'sem';

/// Literature shelf of Arquivos: readable files and Leituras cards, organized by Claude into scientific
/// articles, books and other content, with filters. Opening a book plays it leaving the shelf and opening;
/// an article has its page turned; then the usual reader opens.
class ShelfTab extends StatefulWidget {
  const ShelfTab({super.key, required this.api});

  final FilesApi api;

  @override
  State<ShelfTab> createState() => _ShelfTabState();
}

class _ShelfTabState extends State<ShelfTab> with SingleTickerProviderStateMixin {
  List<LiteratureItem>? _items;
  ShelfOrganizing? _organizing;
  Object? _error;

  /// `null` = all; a [WorkKind] key or [_unclassified].
  String? _material;
  String? _area;
  String _search = '';
  Timer? _polling;
  late final AnimationController _entry = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 1100),
  );

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _polling?.cancel();
    _entry.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final (items, organizing) = await widget.api.literature();
      if (!mounted) return;
      final first = _items == null;
      setState(() {
        _items = items;
        _organizing = organizing;
        _error = null;
      });
      if (first) _entry.forward(from: 0);
      _watch(organizing);
    } catch (e) {
      if (mounted) setState(() => _error = e);
    }
  }

  /// While Claude organizes, the shelf reloads every few seconds (each batch moves books around).
  void _watch(ShelfOrganizing o) {
    if (!o.running) {
      _polling?.cancel();
      _polling = null;
      return;
    }
    _polling ??= Timer.periodic(const Duration(seconds: 4), (_) => _load());
  }

  Future<void> _organize({bool all = false}) async {
    try {
      final o = await widget.api.organizeLiterature(all: all);
      if (!mounted) return;
      setState(() => _organizing = o);
      _watch(o);
      notify(context, 'O Claude está organizando ${o.total} materiais.');
    } on ApiErro catch (e) {
      if (mounted) notify(context, 'Não consegui organizar: ${e.mensagem}');
    }
  }

  bool _matches(LiteratureItem i) {
    if (_material == _unclassified && i.material != null) return false;
    if (_material != null && _material != _unclassified && i.material?.key != _material) return false;
    if (_area != null && i.area != _area) return false;
    if (_search.isEmpty) return true;
    final text = '${i.title} ${i.authors} ${i.subtype} ${i.area} ${i.year ?? ''}'.toLowerCase();
    return text.contains(_search.toLowerCase());
  }

  List<LiteratureItem> get _visible {
    final out = <LiteratureItem>[];
    for (final i in _items ?? const <LiteratureItem>[]) {
      if (_matches(i)) out.add(i);
    }
    out.sort(_byMaterialThenTitle);
    return out;
  }

  static int _materialOrder(LiteratureItem i) => i.material?.index ?? WorkKind.values.length;

  static int _byMaterialThenTitle(LiteratureItem a, LiteratureItem b) {
    final byMaterial = _materialOrder(a).compareTo(_materialOrder(b));
    if (byMaterial != 0) return byMaterial;
    return a.title.toLowerCase().compareTo(b.title.toLowerCase());
  }

  Future<void> _open(LiteratureItem i, Rect from) async {
    final fileId = i.fileId;
    if (fileId == null) {
      return notify(context, '“${i.title}” não tem PDF: anexe em Estudos → Leituras para ler aqui.');
    }
    await playOpening(
      context,
      item: i,
      from: from,
      color: spineColor(i),
      thumbnail: i.ready ? widget.api.thumbnailOf(fileId) : null,
      headers: widget.api.cabecalhos,
    );
    if (!mounted) return;
    try {
      final file = await widget.api.fetch(fileId);
      if (mounted) await openFile(context, widget.api, file);
    } on ApiErro catch (e) {
      if (mounted) notify(context, 'Não consegui abrir: ${e.mensagem}');
    }
  }

  Future<void> _reclassify(LiteratureItem i) async {
    final fileId = i.fileId;
    if (fileId == null) return;
    final chosen = await showDialog<WorkKind>(
      context: context,
      builder: (c) => SimpleDialog(
        title: Text('“${i.title}” é…'),
        children: [
          for (final mat in WorkKind.values)
            SimpleDialogOption(onPressed: () => Navigator.pop(c, mat), child: Text(mat.label)),
        ],
      ),
    );
    if (chosen == null) return;
    await widget.api.setMaterial(fileId, chosen);
    await _load();
  }

  @override
  Widget build(BuildContext context) {
    final items = _items;
    return ColoredBox(
      color: shelfBackground,
      child: Theme(
        data: ThemeData.dark(useMaterial3: true).copyWith(colorScheme: Theme.of(context).colorScheme),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            _toolbar(),
            _materialFilters(),
            _areaFilters(),
            if (_organizing?.running ?? false) _progress(_organizing!),
            if (_organizing?.state == 'erro')
              MaterialBanner(
                content: Text('A organização parou: ${_organizing!.error ?? 'erro'}'),
                actions: [TextButton(onPressed: _organize, child: const Text('Continuar'))],
              ),
            if (_error != null)
              MaterialBanner(
                content: Text('Sem conexão com a estante: $_error'),
                actions: [TextButton(onPressed: _load, child: const Text('Tentar de novo'))],
              ),
            Expanded(child: _body(items)),
          ],
        ),
      ),
    );
  }

  Widget _body(List<LiteratureItem>? items) {
    if (items == null) {
      return Center(child: _error == null ? const CircularProgressIndicator() : const SizedBox());
    }
    final visible = _visible;
    if (visible.isEmpty) {
      return const Center(
        child: Text('Nenhum material aqui.', style: TextStyle(color: Colors.white70)),
      );
    }
    return RefreshIndicator(
      onRefresh: _load,
      child: _ShelfBoard(items: visible, entry: _entry, onOpen: _open, onLongPress: _reclassify),
    );
  }

  Widget _toolbar() {
    final unclassified = (_items ?? const <LiteratureItem>[]).where((i) => i.material == null).length;
    final running = _organizing?.running ?? false;
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
      child: Row(
        spacing: 8,
        children: [
          Expanded(
            child: TextField(
              decoration: const InputDecoration(
                prefixIcon: Icon(Icons.search),
                hintText: 'Buscar por título, autor, área ou ano',
                border: OutlineInputBorder(),
                isDense: true,
              ),
              onChanged: (v) => setState(() => _search = v),
            ),
          ),
          FilledButton.icon(
            onPressed: running ? null : _organize,
            icon: const Icon(Icons.auto_awesome),
            label: Text(unclassified > 0 ? 'Organizar com o Claude ($unclassified)' : 'Organizar com o Claude'),
          ),
          PopupMenuButton<String>(
            tooltip: 'Mais',
            onSelected: (_) => _organize(all: true),
            itemBuilder: (_) => const [
              PopupMenuItem(value: 'todos', child: Text('Reclassificar tudo com o Claude')),
            ],
          ),
        ],
      ),
    );
  }

  int _count(String? key) {
    var n = 0;
    for (final i in _items ?? const <LiteratureItem>[]) {
      if (key == null) {
        n++;
      } else if (key == _unclassified && i.material == null) {
        n++;
      } else if (i.material?.key == key) {
        n++;
      }
    }
    return n;
  }

  Widget _chip(String label, String? key) => Padding(
    padding: const EdgeInsets.only(right: 8),
    child: FilterChip(
      label: Text('$label (${_count(key)})'),
      selected: _material == key,
      onSelected: (_) => setState(() => _material = key),
    ),
  );

  Widget _materialFilters() => SizedBox(
    height: 48,
    child: ListView(
      scrollDirection: Axis.horizontal,
      padding: const EdgeInsets.symmetric(horizontal: 16),
      children: [
        _chip('Todos', null),
        for (final mat in WorkKind.values) _chip(mat.label, mat.key),
        if (_count(_unclassified) > 0) _chip('Sem classificação', _unclassified),
      ],
    ),
  );

  List<String> get _areas {
    final set = <String>{};
    for (final i in _items ?? const <LiteratureItem>[]) {
      if (i.area.isNotEmpty) set.add(i.area);
    }
    return set.toList()..sort();
  }

  Widget _areaFilters() {
    final areas = _areas;
    if (areas.isEmpty) return const SizedBox();
    return SizedBox(
      height: 44,
      child: ListView(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.symmetric(horizontal: 16),
        children: [
          for (final a in <String?>[null, ...areas])
            Padding(
              padding: const EdgeInsets.only(right: 8),
              child: ChoiceChip(
                visualDensity: VisualDensity.compact,
                label: Text(a ?? 'Todas as áreas'),
                selected: _area == a,
                onSelected: (_) => setState(() => _area = a),
              ),
            ),
        ],
      ),
    );
  }

  Widget _progress(ShelfOrganizing o) => Padding(
    padding: const EdgeInsets.fromLTRB(16, 4, 16, 8),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      spacing: 4,
      children: [
        Text('O Claude está organizando: ${o.done} de ${o.total}', style: const TextStyle(color: Colors.white70)),
        LinearProgressIndicator(value: o.total == 0 ? null : o.done / o.total),
      ],
    ),
  );
}

/// Rows of spines standing on black planks; the books rise into place when the shelf loads.
class _ShelfBoard extends StatelessWidget {
  const _ShelfBoard({required this.items, required this.entry, required this.onOpen, required this.onLongPress});

  final List<LiteratureItem> items;
  final Animation<double> entry;
  final Future<void> Function(LiteratureItem, Rect) onOpen;
  final Future<void> Function(LiteratureItem) onLongPress;

  List<List<LiteratureItem>> _rows(double width) {
    final rows = <List<LiteratureItem>>[];
    var row = <LiteratureItem>[];
    var used = 0.0;
    for (final i in items) {
      final w = _spineWidth(i) + _spineGap;
      if (used + w > width && row.isNotEmpty) {
        rows.add(row);
        row = <LiteratureItem>[];
        used = 0;
      }
      row.add(i);
      used += w;
    }
    if (row.isNotEmpty) rows.add(row);
    return rows;
  }

  @override
  Widget build(BuildContext context) => LayoutBuilder(
    builder: (context, c) {
      final rows = _rows(c.maxWidth - 48);
      var index = 0;
      final children = <Widget>[];
      for (final row in rows) {
        children.add(_row(row, index));
        index += row.length;
      }
      return ListView(padding: const EdgeInsets.fromLTRB(16, 8, 16, 96), children: children);
    },
  );

  Widget _row(List<LiteratureItem> row, int firstIndex) {
    final spines = <Widget>[];
    for (var k = 0; k < row.length; k++) {
      spines.add(
        _Spine(
          item: row[k],
          entry: entry,
          order: (firstIndex + k) / (items.length + 1),
          onOpen: onOpen,
          onLongPress: onLongPress,
        ),
      );
    }
    return SizedBox(
      height: _rowHeight + _plankHeight + 18,
      child: Column(
        children: [
          SizedBox(
            height: _rowHeight,
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16),
              child: Row(crossAxisAlignment: CrossAxisAlignment.end, spacing: _spineGap, children: spines),
            ),
          ),
          const _Plank(),
        ],
      ),
    );
  }
}

class _Plank extends StatelessWidget {
  const _Plank();

  @override
  Widget build(BuildContext context) => Container(
    height: _plankHeight,
    decoration: const BoxDecoration(
      gradient: LinearGradient(
        begin: Alignment.topCenter,
        end: Alignment.bottomCenter,
        colors: [_plankTop, _plankBottom],
      ),
      boxShadow: [BoxShadow(color: Colors.black, blurRadius: 12, offset: Offset(0, 8))],
    ),
  );
}

/// One spine: rises into place on load, lifts on hover and opens on tap; long press reclassifies.
class _Spine extends StatefulWidget {
  const _Spine({
    required this.item,
    required this.entry,
    required this.order,
    required this.onOpen,
    required this.onLongPress,
  });

  final LiteratureItem item;
  final Animation<double> entry;

  /// 0–1: position on the shelf, staggers the entry.
  final double order;
  final Future<void> Function(LiteratureItem, Rect) onOpen;
  final Future<void> Function(LiteratureItem) onLongPress;

  @override
  State<_Spine> createState() => _SpineState();
}

class _SpineState extends State<_Spine> {
  bool _hover = false;

  void _tap() {
    final box = context.findRenderObject() as RenderBox?;
    if (box == null) return;
    final origin = box.localToGlobal(Offset.zero);
    widget.onOpen(widget.item, origin & box.size);
  }

  String get _tooltip {
    final i = widget.item;
    final parts = <String>[
      i.title,
      if (i.authors.isNotEmpty) i.authors,
      [?i.material?.label, if (i.subtype.isNotEmpty) i.subtype, if (i.year != null) '${i.year}'].join(' · '),
      if (i.area.isNotEmpty) i.area,
      if (i.highlights > 0) '${i.highlights} destaques',
      if (i.fileId == null) 'Sem PDF (cartão de Leituras)',
    ];
    return parts.where((p) => p.isNotEmpty).join('\n');
  }

  @override
  Widget build(BuildContext context) {
    final i = widget.item;
    final start = (widget.order * 0.6).clamp(0.0, 0.6);
    final curve = CurvedAnimation(parent: widget.entry, curve: Interval(start, start + 0.4, curve: Curves.easeOutBack));
    return AnimatedBuilder(
      animation: curve,
      builder: (context, child) => Opacity(
        opacity: curve.value.clamp(0.0, 1.0),
        child: Transform.translate(offset: Offset(0, (1 - curve.value) * 60), child: child),
      ),
      child: MouseRegion(
        cursor: SystemMouseCursors.click,
        onEnter: (_) => setState(() => _hover = true),
        onExit: (_) => setState(() => _hover = false),
        child: Tooltip(
          message: _tooltip,
          waitDuration: const Duration(milliseconds: 500),
          child: GestureDetector(
            onTap: _tap,
            onLongPress: () => widget.onLongPress(i),
            onSecondaryTap: () => widget.onLongPress(i),
            child: AnimatedContainer(
              duration: const Duration(milliseconds: 160),
              curve: Curves.easeOut,
              transform: Matrix4.translationValues(0, _hover ? -10 : 0, 0),
              width: _spineWidth(i),
              height: _spineHeight(i),
              child: _SpineFace(item: i),
            ),
          ),
        ),
      ),
    );
  }
}

class _SpineFace extends StatelessWidget {
  const _SpineFace({required this.item});

  final LiteratureItem item;

  @override
  Widget build(BuildContext context) {
    final color = spineColor(item);
    final dark = color.computeLuminance() < 0.4;
    final ink = dark ? Colors.white : const Color(0xFF1C1C1C);
    final isArticle = item.material == WorkKind.article;
    return Material(
      color: Colors.transparent,
      child: DecoratedBox(
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(isArticle ? 1 : 3),
          gradient: LinearGradient(
            colors: [Color.lerp(color, Colors.black, 0.3)!, color, Color.lerp(color, Colors.black, 0.2)!],
            stops: const [0, 0.45, 1],
          ),
          border: item.material == null ? Border.all(color: Colors.white24) : null,
        ),
        child: Column(
          children: [
            if (isArticle) Container(height: 10, color: _bandColor(item)),
            if (item.material == WorkKind.book) Container(height: 2, margin: const EdgeInsets.only(top: 10), color: Colors.white24),
            Expanded(
              child: Padding(
                padding: const EdgeInsets.symmetric(vertical: 6),
                child: RotatedBox(
                  quarterTurns: 3,
                  child: Text(
                    item.title,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    textAlign: TextAlign.center,
                    style: TextStyle(color: ink, fontSize: 11, fontWeight: FontWeight.w600, letterSpacing: 0.2),
                  ),
                ),
              ),
            ),
            if (item.year != null)
              Padding(
                padding: const EdgeInsets.only(bottom: 6),
                child: Text('${item.year! % 100}'.padLeft(2, '0'), style: TextStyle(color: ink.withValues(alpha: 0.7), fontSize: 9)),
              ),
          ],
        ),
      ),
    );
  }
}
