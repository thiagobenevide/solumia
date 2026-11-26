import 'package:agent_core/agent_core.dart';
import 'package:flutter/material.dart';

import '../studies_api.dart';
import '../knowledge_models.dart';
import 'readings_screen.dart' show openNote;
import 'projects_screen.dart' show OpenInFile;

/// Trilhas section: the career track (Software Architect) in phases and steps, each with the
/// chapters to read, the practice and the step note. The fronts (Back-end, Dados, IA…) filter the same
/// track. Reading and highlighting happen in the Arquivos reader, through the book linked in the Leituras tab.
class TracksScreen extends StatefulWidget {
  const TracksScreen({super.key, required this.api, this.openInFile});

  final StudiesApi api;
  final OpenInFile? openInFile;

  @override
  State<TracksScreen> createState() => _TracksScreenState();
}

class _TracksScreenState extends State<TracksScreen> {
  StudiesApi get api => widget.api;
  List<KnowledgeTrack>? _tracks;
  KnowledgeTrack? _track;
  List<TrackBook>? _shelf;
  String? _front;
  bool _showShelf = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _retry(Future<void> Function() action) async {
    try {
      await action();
    } on ApiErro catch (e) {
      if (!mounted) return;
      if (_track == null) {
        setState(() => _error = '$e');
      } else {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
      }
    }
  }

  Future<void> _load() => _retry(() async {
    final tracks = _tracks ?? await api.knowledgeTracks();
    if (tracks.isEmpty) return;
    final id = _track?.id ?? tracks.first.id;
    final t = await api.knowledgeTrack(id, front: _front);
    final shelf = _showShelf ? await api.shelf() : _shelf;
    if (mounted) {
      setState(() {
        _tracks = tracks;
        _track = t;
        _shelf = shelf;
        _error = null;
      });
    }
  });

  Future<void> _mark(TrackStep e, Map<String, dynamic> data) => _retry(() async {
    await api.markStep(_track!.id, e.id, data);
    await _load();
  });

  Future<void> _link(TrackBook l) => _retry(() async {
    await api.linkReading(l.id);
    await _load();
    if (mounted) {
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text('“${l.title}” está em Leituras: anexe o PDF lá para ler e grifar.')));
    }
  });

  Future<void> _openPdf(LinkedReading l) async {
    final open = widget.openInFile;
    if (open == null || l.fileId == null) return;
    await open(context, l.fileId!, l.currentPage < 1 ? 1 : l.currentPage);
  }

  Future<void> _note(TrackStep e) => _retry(() async {
    var id = e.noteId;
    if (id == null) {
      final t = _track!;
      final readings = [for (final i in e.readings) '- ${i.book.title} — ${i.chapters}'].join('\n');
      final note = await api.notes.create({
        'titulo': '${t.title} — ${e.title}',
        'pasta': 'Notas/Estudos/${t.area}/${t.title}',
        'tags': ['estudos', 'trilha', for (final f in e.fronts) f.toLowerCase().replaceAll(' ', '-')],
        'propriedades': {'trilha': t.title, 'fase': e.phase},
        'corpo':
            '## Objetivo\n${e.goal}\n\n## Leituras\n$readings\n\n## Conceitos\n'
            '${[for (final c in e.concepts) '- $c'].join('\n')}\n\n## Grifos e ideias\n\n'
            '## Prática\n${e.practice}\n\n## Entregável\n${e.deliverable}\n\n'
            '## Ligações\n- Área: [[${t.area}]]\n- Trilha: [[${t.title}]]\n',
      });
      id = note.id;
      await api.markStep(t.id, e.id, {'nota_id': id});
      await _load();
    }
    if (mounted) await openNote(context, api.notes, id);
  });

  @override
  Widget build(BuildContext context) {
    final t = _track;
    if (_error != null && t == null) {
      return Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          spacing: 12,
          children: [
            Text(_error!),
            FilledButton(onPressed: _load, child: const Text('Tentar de novo')),
          ],
        ),
      );
    }
    if (t == null) return const Center(child: CircularProgressIndicator());
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          _Header(
            track: t,
            tracks: _tracks ?? const [],
            onSwitch: (id) {
              _track = _tracks!.firstWhere((x) => x.id == id);
              _load();
            },
          ),
          const SizedBox(height: 12),
          SegmentedButton<bool>(
            segments: const [
              ButtonSegment(value: false, label: Text('Trilha'), icon: Icon(Icons.route_outlined)),
              ButtonSegment(value: true, label: Text('Estante'), icon: Icon(Icons.shelves)),
            ],
            selected: {_showShelf},
            onSelectionChanged: (s) {
              setState(() => _showShelf = s.first);
              _load();
            },
          ),
          const SizedBox(height: 12),
          if (_showShelf)
            ..._books()
          else ...[
            if (t.next != null) _NextUpCard(next: t.next!),
            const SizedBox(height: 8),
            Wrap(
              spacing: 6,
              runSpacing: 6,
              children: [
                ChoiceChip(
                  label: const Text('Todas as frentes'),
                  selected: _front == null,
                  onSelected: (_) {
                    _front = null;
                    _load();
                  },
                ),
                for (final f in t.fronts)
                  ChoiceChip(
                    label: Text(f),
                    selected: _front == f,
                    onSelected: (_) {
                      _front = f;
                      _load();
                    },
                  ),
              ],
            ),
            const SizedBox(height: 8),
            ..._steps(t),
          ],
        ],
      ),
    );
  }

  List<Widget> _steps(KnowledgeTrack t) {
    final itens = <Widget>[];
    String? phase;
    for (final e in t.steps) {
      if (e.phase != phase) {
        phase = e.phase;
        itens.add(
          Padding(
            padding: const EdgeInsets.only(top: 16, bottom: 4),
            child: Text(phase, style: Theme.of(context).textTheme.titleMedium),
          ),
        );
      }
      itens.add(
        _StepCard(
          step: e,
          onMarkReading: (i, done) => _mark(e, {'leitura': i, 'feita': done}),
          onMarkPractice: (done) => _mark(e, {'pratica': done}),
          onNote: () => _note(e),
          onLink: _link,
          onOpenPdf: widget.openInFile == null ? null : _openPdf,
        ),
      );
    }
    return itens;
  }

  List<Widget> _books() {
    final shelf = _shelf;
    if (shelf == null) return const [Center(child: CircularProgressIndicator())];
    return [_BookShelf(books: shelf, api: api, onOpen: _bookDetails)];
  }

  Future<void> _setOwned(TrackBook l, bool owned) => _retry(() async {
    await api.markBook(l.id, owned);
    await _load();
  });

  Future<void> _bookDetails(TrackBook l) => showDialog<void>(
    context: context,
    builder: (c) => AlertDialog(
      title: Text(l.title),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            [
              l.author,
              if (l.original != l.title) l.original,
              l.edition,
              '${l.hints} indicações na trilha',
              if (l.reading != null) 'em Leituras: ${l.reading!.status}${l.reading!.fileId != null ? ' · PDF' : ''}',
              if (l.url.isNotEmpty) l.url,
            ].join('\n'),
          ),
          const SizedBox(height: 12),
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            title: const Text('Tenho este livro'),
            value: l.owned,
            onChanged: (v) {
              Navigator.pop(c);
              _setOwned(l, v);
            },
          ),
        ],
      ),
      actions: [
        if (l.reading == null && l.type == 'livro')
          TextButton.icon(
            icon: const Icon(Icons.link),
            label: const Text('Ligar às Leituras'),
            onPressed: () {
              Navigator.pop(c);
              _link(l);
            },
          ),
        TextButton(onPressed: () => Navigator.pop(c), child: const Text('Fechar')),
      ],
    ),
  );
}

/// Books facing out on shelves: rows of covers over a plank; books not owned yet are faded.
class _BookShelf extends StatelessWidget {
  const _BookShelf({required this.books, required this.api, required this.onOpen});

  final List<TrackBook> books;
  final StudiesApi api;
  final ValueChanged<TrackBook> onOpen;

  static const double coverWidth = 128;
  static const double gap = 20;

  @override
  Widget build(BuildContext context) => LayoutBuilder(
    builder: (context, box) {
      final perRow = ((box.maxWidth - gap) / (coverWidth + gap)).floor().clamp(1, 99);
      final rows = <Widget>[];
      for (var i = 0; i < books.length; i += perRow) {
        final end = (i + perRow).clamp(0, books.length);
        rows.add(_shelfRow(context, books.sublist(i, end)));
      }
      return Column(children: rows);
    },
  );

  Widget _shelfRow(BuildContext context, List<TrackBook> row) {
    final scheme = Theme.of(context).colorScheme;
    final tiles = <Widget>[];
    for (final b in row) {
      tiles.add(
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: gap / 2),
          child: _BookTile(book: b, api: api, width: coverWidth, onTap: () => onOpen(b)),
        ),
      );
    }
    return Padding(
      padding: const EdgeInsets.only(bottom: 28),
      child: Column(
        children: [
          Row(crossAxisAlignment: CrossAxisAlignment.end, children: tiles),
          Container(
            height: 14,
            decoration: BoxDecoration(
              color: scheme.surfaceContainerHighest,
              borderRadius: BorderRadius.circular(3),
              boxShadow: [
                BoxShadow(color: Colors.black.withValues(alpha: 0.35), blurRadius: 8, offset: const Offset(0, 6)),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _BookTile extends StatelessWidget {
  const _BookTile({required this.book, required this.api, required this.width, required this.onTap});

  final TrackBook book;
  final StudiesApi api;
  final double width;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final cover = book.type == 'livro'
        ? Image.network(
            api.coverUrl(book.id).toString(),
            headers: api.headers,
            fit: BoxFit.cover,
            errorBuilder: (context, error, stack) => _PlainCover(book: book),
          )
        : _PlainCover(book: book);
    return Tooltip(
      message: '${book.title}\n${book.author}${book.owned ? '' : '\nAinda não tenho'}',
      child: InkWell(
        onTap: onTap,
        child: SizedBox(
          width: width,
          child: Opacity(
            opacity: book.owned ? 1 : 0.4,
            child: Stack(
              children: [
                AspectRatio(
                  aspectRatio: 2 / 3,
                  child: Material(
                    elevation: 6,
                    clipBehavior: Clip.antiAlias,
                    borderRadius: const BorderRadius.horizontal(left: Radius.circular(2), right: Radius.circular(5)),
                    child: cover,
                  ),
                ),
                if (book.reading != null)
                  const Positioned(right: 4, top: 4, child: Icon(Icons.bookmark, size: 20, color: Colors.amber)),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// Fallback cover (no image found, or a web document): title and author on a tinted board.
class _PlainCover extends StatelessWidget {
  const _PlainCover({required this.book});

  final TrackBook book;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final text = Theme.of(context).textTheme;
    return Container(
      color: scheme.primaryContainer,
      padding: const EdgeInsets.all(10),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(book.type == 'doc' ? Icons.public : Icons.menu_book_outlined, color: scheme.onPrimaryContainer),
          const SizedBox(height: 8),
          Expanded(
            child: Text(
              book.title,
              style: text.titleSmall?.copyWith(color: scheme.onPrimaryContainer),
              overflow: TextOverflow.fade,
            ),
          ),
          Text(
            book.author,
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
            style: text.labelSmall?.copyWith(color: scheme.onPrimaryContainer),
          ),
        ],
      ),
    );
  }
}

class _Header extends StatelessWidget {
  const _Header({required this.track, required this.tracks, required this.onSwitch});

  final KnowledgeTrack track;
  final List<KnowledgeTrack> tracks;
  final ValueChanged<String> onSwitch;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context).textTheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      spacing: 6,
      children: [
        if (tracks.length > 1)
          DropdownButton<String>(
            value: track.id,
            items: [for (final t in tracks) DropdownMenuItem(value: t.id, child: Text('${t.area} · ${t.title}'))],
            onChanged: (id) => id == null ? null : onSwitch(id),
          )
        else
          Text('${track.area} · ${track.title}', style: theme.headlineSmall),
        Text(track.descricao),
        LinearProgressIndicator(value: track.progress),
        Text(
          '${track.completedSteps} de ${track.totalSteps} etapas concluídas'
          '${track.front == null ? '' : ' em ${track.front}'} · ${(track.progress * 100).round()}%',
          style: theme.bodySmall,
        ),
      ],
    );
  }
}

class _NextUpCard extends StatelessWidget {
  const _NextUpCard({required this.next});

  final NextUp next;

  @override
  Widget build(BuildContext context) {
    final p = next;
    final i = p.hint;
    final (icone, title, text) = switch (p.type) {
      'leitura' => (Icons.auto_stories, 'Leia agora', '${i!.book.title} — ${i.chapters}\n${i.focus}'),
      'conseguir' => (
        Icons.shopping_bag_outlined,
        'Próxima leitura (livro que falta na estante)',
        '${i!.book.title} — ${i.chapters}\n${i.focus}',
      ),
      _ => (Icons.build_outlined, 'Hora da prática', p.practice),
    };
    return Card(
      color: Theme.of(context).colorScheme.primaryContainer,
      child: ListTile(
        leading: Icon(icone),
        title: Text('$title · ${p.step}'),
        subtitle: Text('${p.phase}\n$text'),
        isThreeLine: true,
      ),
    );
  }
}

class _StepCard extends StatelessWidget {
  const _StepCard({
    required this.step,
    required this.onMarkReading,
    required this.onMarkPractice,
    required this.onNote,
    required this.onLink,
    this.onOpenPdf,
  });

  final TrackStep step;
  final void Function(int score, bool done) onMarkReading;
  final ValueChanged<bool> onMarkPractice;
  final VoidCallback onNote;
  final ValueChanged<TrackBook> onLink;
  final ValueChanged<LinkedReading>? onOpenPdf;

  @override
  Widget build(BuildContext context) {
    final e = step;
    final theme = Theme.of(context);
    return Card(
      child: ExpansionTile(
        leading: e.completed
            ? Icon(Icons.check_circle, color: theme.colorScheme.primary)
            : SizedBox.square(dimension: 28, child: CircularProgressIndicator(value: e.progress, strokeWidth: 3)),
        title: Text(e.title),
        subtitle: Text(e.fronts.join(' · ')),
        childrenPadding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
        expandedCrossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(e.goal),
          const SizedBox(height: 8),
          Wrap(
            spacing: 4,
            runSpacing: 4,
            children: [for (final c in e.concepts) Chip(label: Text(c), visualDensity: VisualDensity.compact)],
          ),
          const SizedBox(height: 8),
          Text('Leituras', style: theme.textTheme.titleSmall),
          for (final i in e.readings)
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: Checkbox(value: i.done != null, onChanged: (v) => onMarkReading(i.score, v ?? false)),
              title: Text('${i.book.title} — ${i.chapters}'),
              subtitle: Text(
                [
                  i.focus,
                  if (!i.book.owned) 'Ainda não está na sua estante',
                  if (i.book.url.isNotEmpty) i.book.url,
                  if (i.done != null) 'Lido em ${i.done}',
                ].join('\n'),
              ),
              trailing: switch (i.book.reading) {
                final LinkedReading l when l.fileId != null && onOpenPdf != null => IconButton(
                  tooltip: 'Abrir o PDF para ler e grifar',
                  icon: const Icon(Icons.picture_as_pdf_outlined),
                  onPressed: () => onOpenPdf!(l),
                ),
                null when i.book.type == 'livro' => IconButton(
                  tooltip: 'Ligar às Leituras (para anexar o PDF e grifar)',
                  icon: const Icon(Icons.link),
                  onPressed: () => onLink(i.book),
                ),
                _ => null,
              },
            ),
          const SizedBox(height: 4),
          CheckboxListTile(
            contentPadding: EdgeInsets.zero,
            controlAffinity: ListTileControlAffinity.leading,
            value: e.practiceDone != null,
            onChanged: (v) => onMarkPractice(v ?? false),
            title: const Text('Prática'),
            subtitle: Text('${e.practice}\nEntregável: ${e.deliverable}'),
          ),
          Align(
            alignment: Alignment.centerRight,
            child: OutlinedButton.icon(
              onPressed: onNote,
              icon: Icon(e.noteId == null ? Icons.note_add_outlined : Icons.sticky_note_2_outlined),
              label: Text(e.noteId == null ? 'Criar nota da etapa' : 'Abrir nota da etapa'),
            ),
          ),
        ],
      ),
    );
  }
}
