import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../files_api.dart';
import '../models.dart';
import 'highlight_actions.dart';
import 'shelf_parts.dart';

/// ABNT-like reference: "SOBRENOME, N.; SOBRENOME, N. Título. Ano."
String citationOf(LiteratureItem i) {
  final authors = <String>[];
  for (final a in i.authors.split(';')) {
    final name = a.trim();
    if (name.isEmpty) continue;
    final comma = name.indexOf(',');
    if (comma < 0) {
      authors.add(name.toUpperCase());
    } else {
      authors.add('${name.substring(0, comma).toUpperCase()}${name.substring(comma)}');
    }
  }
  final parts = <String>[
    if (authors.isNotEmpty) authors.join('; '),
    i.title,
    if (i.year != null) '${i.year}',
  ];
  return '${parts.join('. ')}.';
}

/// Right panel of the shelf: the chosen work with its cover, summary, actions, tags and quick notes.
class ShelfDetail extends StatefulWidget {
  const ShelfDetail({
    super.key,
    required this.api,
    required this.item,
    required this.onRead,
    required this.onAnnotate,
    required this.onReclassify,
    required this.onClose,
  });

  final FilesApi api;
  final LiteratureItem item;
  final VoidCallback onRead;
  final VoidCallback onAnnotate;
  final ValueChanged<WorkKind> onReclassify;
  final VoidCallback onClose;

  @override
  State<ShelfDetail> createState() => _ShelfDetailState();
}

class _ShelfDetailState extends State<ShelfDetail> {
  late final TextEditingController _notes = TextEditingController(text: widget.item.notes);
  Timer? _typing;
  bool _saved = true;

  @override
  void didUpdateWidget(ShelfDetail old) {
    super.didUpdateWidget(old);
    if (old.item.id != widget.item.id) {
      _flush(old.item);
      _notes.text = widget.item.notes;
    }
  }

  @override
  void dispose() {
    _flush(widget.item);
    _notes.dispose();
    super.dispose();
  }

  void _changed(String _) {
    _saved = false;
    _typing?.cancel();
    _typing = Timer(const Duration(milliseconds: 900), () => _flush(widget.item));
  }

  void _flush(LiteratureItem item) {
    _typing?.cancel();
    final fileId = item.fileId;
    if (_saved || fileId == null) return;
    _saved = true;
    widget.api.saveShelfNotes(fileId, _notes.text);
  }

  Future<void> _cite() async {
    await Clipboard.setData(ClipboardData(text: citationOf(widget.item)));
    if (mounted) notify(context, 'Citação copiada.');
  }

  @override
  Widget build(BuildContext context) {
    final i = widget.item;
    final theme = Theme.of(context);
    final hasFile = i.fileId != null;
    return ColoredBox(
      color: panelColor,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(20, 12, 20, 24),
        children: [
          Align(
            alignment: Alignment.topRight,
            child: IconButton(tooltip: 'Fechar', icon: const Icon(Icons.close), onPressed: widget.onClose),
          ),
          Center(
            child: ShelfCover(
              item: i,
              thumbnail: hasFile && i.ready ? widget.api.thumbnailOf(i.fileId!) : null,
              headers: widget.api.cabecalhos,
              scale: 1.25,
            ),
          ),
          const SizedBox(height: 20),
          Text(i.title, style: theme.textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w700, color: Colors.white)),
          const SizedBox(height: 6),
          Text(
            [if (i.authors.isNotEmpty) i.authors, if (i.year != null) '${i.year}'].join(' · '),
            style: const TextStyle(color: Colors.white60),
          ),
          const SizedBox(height: 12),
          Text(
            i.summary.isEmpty ? 'Sem resumo ainda: use “Organizar com o Claude”.' : i.summary,
            style: TextStyle(color: i.summary.isEmpty ? Colors.white38 : Colors.white70, height: 1.4),
          ),
          const SizedBox(height: 16),
          _action(Icons.description_outlined, 'Ler agora (PDF)', hasFile ? widget.onRead : null),
          _action(Icons.edit_outlined, 'Fazer anotações', hasFile ? widget.onAnnotate : null),
          _action(Icons.format_quote, 'Gerar citação', _cite),
          const SizedBox(height: 12),
          Wrap(
            spacing: 6,
            runSpacing: 6,
            children: [
              for (final t in <String>[
                if (i.area.isNotEmpty) i.area,
                if (i.subtype.isNotEmpty) i.subtype,
                ?i.readingStatus,
                if (i.highlights > 0) '${i.highlights} destaques',
              ])
                Chip(label: Text(t), visualDensity: VisualDensity.compact),
            ],
          ),
          if (hasFile) ...[
            const SizedBox(height: 12),
            const Text('Tipo', style: TextStyle(color: Colors.white54, fontSize: 13)),
            const SizedBox(height: 6),
            SegmentedButton<WorkKind>(
              emptySelectionAllowed: true,
              showSelectedIcon: false,
              segments: const [
                ButtonSegment(value: WorkKind.article, label: Text('Artigo')),
                ButtonSegment(value: WorkKind.book, label: Text('Livro')),
                ButtonSegment(value: WorkKind.other, label: Text('Outro')),
              ],
              selected: {?i.material},
              onSelectionChanged: (s) {
                if (s.isNotEmpty) widget.onReclassify(s.first);
              },
            ),
            const SizedBox(height: 16),
            const Text('Notas rápidas', style: TextStyle(color: Colors.white54, fontSize: 13)),
            const SizedBox(height: 6),
            TextField(
              controller: _notes,
              minLines: 3,
              maxLines: 8,
              onChanged: _changed,
              decoration: const InputDecoration(border: OutlineInputBorder(), isDense: true),
            ),
          ],
        ],
      ),
    );
  }

  Widget _action(IconData icon, String label, VoidCallback? onPressed) => Padding(
    padding: const EdgeInsets.only(bottom: 8),
    child: OutlinedButton.icon(
      style: OutlinedButton.styleFrom(
        minimumSize: const Size.fromHeight(42),
        alignment: Alignment.centerLeft,
        foregroundColor: Colors.white,
        side: const BorderSide(color: Colors.white24),
      ),
      onPressed: onPressed,
      icon: Icon(icon, size: 18),
      label: Text(label),
    ),
  );
}
