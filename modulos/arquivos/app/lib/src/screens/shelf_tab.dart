import 'dart:async';

import 'package:agent_core/agent_core.dart';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';

import '../files_api.dart';
import '../models.dart';
import 'highlight_actions.dart';
import 'library_screen.dart';
import 'shelf_detail.dart';
import 'shelf_opening.dart';
import 'shelf_parts.dart';

const _background = Color(0xFF0E0F13);

/// Content filters of the left panel (`tese` comes from the subtype Claude wrote).
const _contentArticle = 'artigo';
const _contentBook = 'livro';
const _contentThesis = 'tese';
const _contentOther = 'outro';
const _contentUnclassified = 'sem';

const _quickUnread = 'naolidos';
const _quickReading = 'lendo';
const _quickHighlights = 'destaques';
const _quickNotes = 'notas';

const _sortTitle = 'titulo';
const _sortYear = 'ano';
const _sortAuthor = 'autor';

/// Literature shelf of Arquivos: covers facing out on a black bookcase, filters by theme, content and
/// reading on the left, the chosen work on the right. Claude classifies (article, book, other) and summarizes.
/// Opening a book plays it leaving the shelf and opening; an article has its page turned.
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

  String? _theme;
  String? _content;
  String? _quick;
  String _sort = _sortTitle;
  String _search = '';
  bool _sidebar = true;
  String? _selectedId;
  Rect? _selectedRect;
  String? _sending;
  Timer? _polling;
  late final AnimationController _entry = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 1200),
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

  // --- data ---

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

  Future<void> _import() async {
    final chosen = await FilePicker.pickFiles(
      dialogTitle: 'Importar PDF ou livro',
      type: FileType.custom,
      allowedExtensions: acceptedExtensions,
    );
    if (chosen.isEmpty || !mounted) return;
    for (final (i, f) in chosen.indexed) {
      setState(() => _sending = 'Enviando ${i + 1}/${chosen.length}');
      try {
        final bytes = await f.xFile.readAsBytes();
        await widget.api.send(f.name, bytes);
      } on ApiErro catch (e) {
        if (mounted) notify(context, '${f.name}: ${e.mensagem}');
      }
    }
    if (!mounted) return;
    setState(() => _sending = null);
    await _load();
  }

  // --- filters ---

  bool _contentMatches(LiteratureItem i) => switch (_content) {
    null => true,
    _contentThesis => isThesis(i),
    _contentUnclassified => i.material == null,
    _contentArticle => i.material == WorkKind.article && !isThesis(i),
    _contentBook => i.material == WorkKind.book,
    _contentOther => i.material == WorkKind.other && !isThesis(i),
    _ => true,
  };

  bool _quickMatches(LiteratureItem i) => switch (_quick) {
    _quickUnread => i.readingStatus != 'lido',
    _quickReading => i.readingStatus == 'lendo',
    _quickHighlights => i.highlights > 0,
    _quickNotes => i.notes.trim().isNotEmpty,
    _ => true,
  };

  bool _matches(LiteratureItem i) {
    if (_theme != null && i.area != _theme) return false;
    if (!_contentMatches(i) || !_quickMatches(i)) return false;
    if (_search.isEmpty) return true;
    final text = '${i.title} ${i.authors} ${i.subtype} ${i.area} ${i.year ?? ''}'.toLowerCase();
    return text.contains(_search.toLowerCase());
  }

  int _compare(LiteratureItem a, LiteratureItem b) {
    if (_sort == _sortYear) {
      final byYear = (b.year ?? 0).compareTo(a.year ?? 0);
      if (byYear != 0) return byYear;
    }
    if (_sort == _sortAuthor) {
      final byAuthor = a.authors.toLowerCase().compareTo(b.authors.toLowerCase());
      if (byAuthor != 0) return byAuthor;
    }
    return a.title.toLowerCase().compareTo(b.title.toLowerCase());
  }

  List<LiteratureItem> get _visible {
    final out = <LiteratureItem>[];
    for (final i in _items ?? const <LiteratureItem>[]) {
      if (_matches(i)) out.add(i);
    }
    out.sort(_compare);
    return out;
  }

  int _countWhere(bool Function(LiteratureItem) test) {
    var n = 0;
    for (final i in _items ?? const <LiteratureItem>[]) {
      if (test(i)) n++;
    }
    return n;
  }

  List<String> get _areas {
    final set = <String>{};
    for (final i in _items ?? const <LiteratureItem>[]) {
      if (i.area.isNotEmpty) set.add(i.area);
    }
    return set.toList()..sort();
  }

  LiteratureItem? get _selected {
    for (final i in _items ?? const <LiteratureItem>[]) {
      if (i.id == _selectedId) return i;
    }
    return null;
  }

  void _clearFilters() => setState(() {
    _theme = null;
    _content = null;
    _quick = null;
  });

  // --- actions on a work ---

  Uri? _thumb(LiteratureItem i) => i.fileId != null && i.ready ? widget.api.thumbnailOf(i.fileId!) : null;

  void _select(LiteratureItem i, Rect rect, {required bool narrow}) {
    setState(() {
      _selectedId = i.id;
      _selectedRect = rect;
    });
    if (narrow) _detailSheet(i);
  }

  Future<void> _open(LiteratureItem i, {bool annotate = false}) async {
    final fileId = i.fileId;
    if (fileId == null) {
      return notify(context, '“${i.title}” não tem PDF: anexe em Estudos → Leituras para ler aqui.');
    }
    // fetched while the scene plays: no wait before it starts
    final file = widget.api.fetch(fileId);
    final size = MediaQuery.sizeOf(context);
    await playOpening(
      context,
      item: i,
      from: _selectedRect ?? Rect.fromCenter(center: size.center(Offset.zero), width: coverWidth, height: coverHeight),
      color: coverColor(i),
      thumbnail: _thumb(i),
      headers: widget.api.cabecalhos,
      onOpen: () => unawaited(_launch(file, annotate)),
    );
  }

  /// Opens the reader (under the opening scene) and reloads the shelf when it closes.
  Future<void> _launch(Future<FileItem> file, bool annotate) async {
    try {
      final f = await file;
      if (!mounted) return;
      await openFile(context, widget.api, f, read: annotate);
      if (mounted) await _load();
    } on ApiErro catch (e) {
      if (mounted) notify(context, 'Não consegui abrir: ${e.mensagem}');
    }
  }

  Future<void> _reclassify(LiteratureItem i, WorkKind kind) async {
    final fileId = i.fileId;
    if (fileId == null) return;
    await widget.api.setMaterial(fileId, kind);
    await _load();
  }

  Widget _detailFor(LiteratureItem i, {VoidCallback? onClose}) => ShelfDetail(
    key: ValueKey(i.id),
    api: widget.api,
    item: i,
    onRead: () => _open(i),
    onAnnotate: () => _open(i, annotate: true),
    onReclassify: (k) => _reclassify(i, k),
    onClose: onClose ?? () => setState(() => _selectedId = null),
  );

  Future<void> _detailSheet(LiteratureItem i) async {
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: panelColor,
      builder: (c) => FractionallySizedBox(
        heightFactor: 0.85,
        child: _detailFor(i, onClose: () => Navigator.pop(c)),
      ),
    );
    if (mounted) setState(() => _selectedId = null);
  }

  // --- layout ---

  @override
  Widget build(BuildContext context) => Theme(
    data: ThemeData.dark(useMaterial3: true).copyWith(colorScheme: Theme.of(context).colorScheme),
    child: ColoredBox(
      color: _background,
      child: LayoutBuilder(
        builder: (context, c) {
          final narrow = c.maxWidth < 900;
          final showSidebar = _sidebar && c.maxWidth >= 1100;
          final selected = _selected;
          return Row(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              if (showSidebar) SizedBox(width: 250, child: _sidePanel()),
              Expanded(child: _center(narrow)),
              if (!narrow && selected != null) SizedBox(width: 340, child: _detailFor(selected)),
            ],
          );
        },
      ),
    ),
  );

  Widget _sidePanel() {
    final entries = <Widget>[
      const SizedBox(height: 10),
      SideEntry(
        icon: Icons.home_outlined,
        label: 'Biblioteca principal',
        selected: _theme == null && _content == null && _quick == null,
        count: _items?.length,
        onTap: _clearFilters,
      ),
      const SideHeader('Por tema'),
    ];
    for (final a in _areas) {
      entries.add(
        SideEntry(
          icon: Icons.label_outline,
          label: a,
          selected: _theme == a,
          count: _countWhere((i) => i.area == a),
          onTap: () => setState(() => _theme = _theme == a ? null : a),
        ),
      );
    }
    entries.add(const SideHeader('Por conteúdo'));
    entries.addAll([
      _contentEntry(Icons.article_outlined, 'Artigos científicos', _contentArticle),
      _contentEntry(Icons.menu_book_outlined, 'Livros', _contentBook),
      _contentEntry(Icons.school_outlined, 'Teses e dissertações', _contentThesis),
      _contentEntry(Icons.folder_outlined, 'Outros conteúdos', _contentOther),
    ]);
    if (_countWhere((i) => i.material == null) > 0) {
      entries.add(_contentEntry(Icons.help_outline, 'Sem classificação', _contentUnclassified));
    }
    entries.add(const SideHeader('Filtros rápidos'));
    entries.addAll([
      _quickEntry(Icons.visibility_off_outlined, 'Não lidos', _quickUnread),
      _quickEntry(Icons.auto_stories_outlined, 'Lendo agora', _quickReading),
      _quickEntry(Icons.border_color_outlined, 'Com destaques', _quickHighlights),
      _quickEntry(Icons.sticky_note_2_outlined, 'Com notas', _quickNotes),
    ]);
    entries.add(const SideHeader('Ordenar'));
    entries.addAll([
      _sortEntry(Icons.sort_by_alpha, 'Título', _sortTitle),
      _sortEntry(Icons.calendar_month_outlined, 'Ano de publicação', _sortYear),
      _sortEntry(Icons.person_outline, 'Por autor', _sortAuthor),
    ]);
    return ColoredBox(color: panelColor, child: ListView(children: entries));
  }

  Widget _contentEntry(IconData icon, String label, String key) {
    final probe = _content;
    _content = key;
    final count = _countWhere(_contentMatches);
    _content = probe;
    return SideEntry(
      icon: icon,
      label: label,
      selected: _content == key,
      count: count,
      onTap: () => setState(() => _content = _content == key ? null : key),
    );
  }

  Widget _quickEntry(IconData icon, String label, String key) {
    final probe = _quick;
    _quick = key;
    final count = _countWhere(_quickMatches);
    _quick = probe;
    return SideEntry(
      icon: icon,
      label: label,
      selected: _quick == key,
      count: count,
      onTap: () => setState(() => _quick = _quick == key ? null : key),
    );
  }

  Widget _sortEntry(IconData icon, String label, String key) => SideEntry(
    icon: icon,
    label: label,
    selected: _sort == key,
    onTap: () => setState(() => _sort = key),
  );

  Widget _center(bool narrow) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      _topBar(),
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
      Expanded(child: _shelf(narrow)),
    ],
  );

  Widget _topBar() {
    final unclassified = _countWhere((i) => i.material == null);
    final running = _organizing?.running ?? false;
    // phone: the two actions become icon buttons so the search keeps a usable width
    final compact = MediaQuery.sizeOf(context).width < 600;
    final organizeLabel = unclassified > 0 ? 'Organizar com o Claude ($unclassified)' : 'Organizar com o Claude';
    return Padding(
      padding: const EdgeInsets.fromLTRB(12, 12, 12, 10),
      child: Row(
        spacing: 8,
        children: [
          IconButton(
            tooltip: _sidebar ? 'Esconder filtros' : 'Mostrar filtros',
            icon: Icon(_sidebar ? Icons.view_sidebar_outlined : Icons.view_sidebar),
            onPressed: () => setState(() => _sidebar = !_sidebar),
          ),
          Expanded(
            child: TextField(
              decoration: const InputDecoration(
                prefixIcon: Icon(Icons.search),
                hintText: 'Buscar na biblioteca…',
                border: OutlineInputBorder(),
                isDense: true,
              ),
              onChanged: (v) => setState(() => _search = v),
            ),
          ),
          if (compact)
            Badge(
              isLabelVisible: unclassified > 0,
              label: Text('$unclassified'),
              child: IconButton.filledTonal(
                tooltip: organizeLabel,
                onPressed: running ? null : _organize,
                icon: const Icon(Icons.auto_awesome),
              ),
            )
          else
            FilledButton.tonalIcon(
              onPressed: running ? null : _organize,
              icon: const Icon(Icons.auto_awesome, size: 18),
              label: Text(organizeLabel),
            ),
          PopupMenuButton<String>(
            tooltip: 'Mais',
            onSelected: (_) => _organize(all: true),
            itemBuilder: (_) => const [
              PopupMenuItem(value: 'todos', child: Text('Reclassificar e resumir tudo com o Claude')),
            ],
          ),
          if (compact)
            IconButton.filled(
              tooltip: _sending ?? 'Importar PDF/Livro',
              onPressed: _sending == null ? _import : null,
              icon: const Icon(Icons.upload_file),
            )
          else
            FilledButton.icon(
              onPressed: _sending == null ? _import : null,
              icon: const Icon(Icons.upload_file, size: 18),
              label: Text(_sending ?? 'Importar PDF/Livro'),
            ),
        ],
      ),
    );
  }

  Widget _progress(ShelfOrganizing o) => Padding(
    padding: const EdgeInsets.fromLTRB(16, 0, 16, 10),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      spacing: 4,
      children: [
        Text('O Claude está organizando: ${o.done} de ${o.total}', style: const TextStyle(color: Colors.white70)),
        LinearProgressIndicator(value: o.total == 0 ? null : o.done / o.total),
      ],
    ),
  );

  Widget _shelf(bool narrow) {
    if (_items == null) {
      return Center(child: _error == null ? const CircularProgressIndicator() : const SizedBox());
    }
    final visible = _visible;
    return Container(
      margin: const EdgeInsets.fromLTRB(12, 0, 12, 12),
      decoration: BoxDecoration(
        color: caseBack,
        border: Border.all(color: caseFrame, width: 10),
        borderRadius: BorderRadius.circular(6),
        boxShadow: const [BoxShadow(color: Colors.black, blurRadius: 18)],
      ),
      child: visible.isEmpty
          ? const Center(child: Text('Nenhum material com esses filtros.', style: TextStyle(color: Colors.white60)))
          : LayoutBuilder(builder: (context, c) => _rows(visible, c.maxWidth, c.maxHeight, narrow)),
    );
  }

  Widget _rows(List<LiteratureItem> visible, double width, double height, bool narrow) {
    var columns = ((width - 24) / slotWidth).floor();
    if (columns < 1) columns = 1;
    // phone: at least two books per plank, the covers shrunk to fit
    if (columns < 2) columns = 2;
    var scale = (width - 24) / columns / slotWidth;
    if (scale > 1) scale = 1;
    var rowCount = (visible.length / columns).ceil();
    // empty planks down to the bottom: it reads as a bookcase, not as a list
    final fill = (height / _rowHeight(scale)).ceil();
    if (rowCount < fill) rowCount = fill;
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView.builder(
        padding: const EdgeInsets.only(top: 8, bottom: 24),
        itemCount: rowCount,
        itemBuilder: (context, r) {
          final start = r * columns;
          if (start >= visible.length) return _row(const [], start, visible.length, narrow, scale);
          var end = start + columns;
          if (end > visible.length) end = visible.length;
          return _row(visible.sublist(start, end), start, visible.length, narrow, scale);
        },
      ),
    );
  }

  static double _rowHeight(double scale) => coverHeight * scale + 44 + plankHeight;

  Widget _row(List<LiteratureItem> row, int firstIndex, int total, bool narrow, double scale) {
    final slots = <Widget>[];
    for (var k = 0; k < row.length; k++) {
      final item = row[k];
      slots.add(
        _ShelfSlot(
          key: ValueKey(item.id),
          item: item,
          thumbnail: _thumb(item),
          headers: widget.api.cabecalhos,
          selected: item.id == _selectedId,
          scale: scale,
          entry: _entry,
          order: total == 0 ? 0 : (firstIndex + k) / total,
          onTap: (rect) => _select(item, rect, narrow: narrow),
          onOpen: (rect) {
            _selectedRect = rect;
            _open(item);
          },
        ),
      );
    }
    return SizedBox(
      height: _rowHeight(scale),
      child: Stack(
        children: [
          const Positioned.fill(child: ShelfBackdrop()),
          const Positioned(left: 0, right: 0, bottom: 0, child: ShelfPlank()),
          Positioned(
            left: 12,
            right: 12,
            bottom: plankHeight,
            top: 0,
            child: Row(crossAxisAlignment: CrossAxisAlignment.end, children: slots),
          ),
        ],
      ),
    );
  }
}

/// One cover standing on the plank: rises into place on load, lifts on hover, jumps out tilted and glowing
/// when chosen. Tap chooses, a tap on the chosen one opens.
class _ShelfSlot extends StatefulWidget {
  const _ShelfSlot({
    super.key,
    required this.item,
    required this.thumbnail,
    required this.headers,
    required this.selected,
    this.scale = 1,
    required this.entry,
    required this.order,
    required this.onTap,
    required this.onOpen,
  });

  final LiteratureItem item;
  final Uri? thumbnail;
  final Map<String, String> headers;
  final bool selected;
  final double scale;
  final Animation<double> entry;
  final double order;
  final ValueChanged<Rect> onTap;
  final ValueChanged<Rect> onOpen;

  @override
  State<_ShelfSlot> createState() => _ShelfSlotState();
}

class _ShelfSlotState extends State<_ShelfSlot> {
  bool _hover = false;

  Rect _rect() {
    final box = context.findRenderObject() as RenderBox?;
    if (box == null) return Rect.zero;
    return box.localToGlobal(Offset.zero) & box.size;
  }

  /// The first tap chooses (the panel opens); a tap on the chosen one opens it.
  void _tap() {
    if (widget.selected) {
      widget.onOpen(_rect());
    } else {
      widget.onTap(_rect());
    }
  }

  double get _lift {
    if (widget.selected) return 1;
    if (_hover) return 0.25;
    return 0;
  }

  @override
  Widget build(BuildContext context) {
    final start = (widget.order * 0.6).clamp(0.0, 0.6);
    final entry = CurvedAnimation(parent: widget.entry, curve: Interval(start, start + 0.4, curve: Curves.easeOutBack));
    return SizedBox(
      width: slotWidth * widget.scale,
      child: Center(
        child: AnimatedBuilder(
          animation: entry,
          builder: (context, child) => Opacity(
            opacity: entry.value.clamp(0.0, 1.0),
            child: Transform.translate(offset: Offset(0, (1 - entry.value) * 50), child: child),
          ),
          child: MouseRegion(
            cursor: SystemMouseCursors.click,
            onEnter: (_) => setState(() => _hover = true),
            onExit: (_) => setState(() => _hover = false),
            child: GestureDetector(
              onTap: _tap,
              child: TweenAnimationBuilder<double>(
                tween: Tween(end: _lift),
                duration: const Duration(milliseconds: 320),
                curve: Curves.easeOutBack,
                builder: (context, v, child) => Transform(
                  alignment: Alignment.bottomCenter,
                  transform: Matrix4.identity()
                    ..translateByDouble(0, -18 * v, 0, 1)
                    ..rotateZ(-0.1 * (widget.selected ? v : 0))
                    ..scaleByDouble(1 + 0.12 * v, 1 + 0.12 * v, 1, 1),
                  child: DecoratedBox(
                    decoration: BoxDecoration(
                      boxShadow: [
                        if (widget.selected)
                          BoxShadow(color: const Color(0xFF7AB8FF).withValues(alpha: 0.45 * v), blurRadius: 34, spreadRadius: 2),
                      ],
                    ),
                    child: child,
                  ),
                ),
                child: Tooltip(
                  message: widget.item.title,
                  waitDuration: const Duration(milliseconds: 600),
                  child: ShelfCover(
                    item: widget.item,
                    thumbnail: widget.thumbnail,
                    headers: widget.headers,
                    scale: widget.scale,
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
