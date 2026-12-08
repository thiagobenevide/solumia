import 'package:flutter/material.dart';

import '../models.dart' show Json;
import '../ui/solumia.dart';

/// Left column of the wide Style Studio (reference screen 5): one row per section (the existing tabs), the open one
/// highlighted, and at the bottom what the style is used for.
class StyleSectionNav extends StatelessWidget {
  const StyleSectionNav({super.key, required this.sections, required this.selected, required this.onSelect});

  final List<(IconData, String)> sections;
  final int selected;
  final ValueChanged<int> onSelect;

  @override
  Widget build(BuildContext context) {
    final rows = <Widget>[];
    for (var i = 0; i < sections.length; i++) {
      final (icon, label) = sections[i];
      final active = i == selected;
      rows.add(
        Padding(
          padding: const EdgeInsets.only(bottom: 2),
          child: Material(
            color: active ? SColors.primaryContainer : Colors.transparent,
            borderRadius: sControlRadius,
            child: InkWell(
              borderRadius: sControlRadius,
              onTap: () => onSelect(i),
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                decoration: BoxDecoration(
                  borderRadius: sControlRadius,
                  border: Border.all(color: active ? SColors.primary : Colors.transparent),
                ),
                child: Row(
                  children: [
                    Icon(icon, size: 18, color: active ? SColors.primaryHover : SColors.textSecondary),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Text(label, style: SText.labelLg.copyWith(color: active ? SColors.text : SColors.textSecondary)),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      );
    }
    return Container(
      width: 260,
      decoration: const BoxDecoration(
        color: SColors.recessed,
        border: Border(right: BorderSide(color: SColors.border)),
      ),
      padding: const EdgeInsets.all(12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const SectionLabel('Seções do estilo'),
          ...rows,
          const Spacer(),
          SCard(
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('USADO POR', style: SText.labelSm),
                const SizedBox(height: 4),
                Text('Vídeos novos do canal', style: SText.bodySm.copyWith(color: SColors.text)),
                const SizedBox(height: 4),
                Text('Mudanças só valem para vídeos novos', style: SText.bodySm),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// Right column of the wide Style Studio: compact summary of the loaded style — palette (swatch + hex), fonts by
/// role, motion and the triggers. Read-only: editing stays in the sections.
class StyleInspector extends StatelessWidget {
  const StyleInspector({
    super.key,
    required this.style,
    required this.palette,
    required this.roleNames,
    required this.fontRoles,
  });

  final Json style;

  /// Role → color as typed in the Identity section (live while editing).
  final Map<String, Color> palette;
  final Map<String, String> roleNames;
  final Map<String, String> fontRoles;

  @override
  Widget build(BuildContext context) => Container(
    width: 320,
    decoration: const BoxDecoration(
      color: SColors.recessed,
      border: Border(left: BorderSide(color: SColors.border)),
    ),
    child: ListView(
      padding: const EdgeInsets.all(16),
      children: [
        _paletteCard(),
        const SizedBox(height: 12),
        _fontsCard(),
        const SizedBox(height: 12),
        _motionCard(),
        const SizedBox(height: 12),
        _triggersCard(),
      ],
    ),
  );

  Widget _paletteCard() {
    final skin = style['pele'] as Json? ?? const {};
    final rows = <Widget>[];
    for (final entry in palette.entries) {
      rows.add(
        Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: Row(
            children: [
              Container(
                width: 24,
                height: 24,
                decoration: BoxDecoration(
                  color: entry.value,
                  borderRadius: BorderRadius.circular(6),
                  border: Border.all(color: SColors.border),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(child: Text(roleNames[entry.key] ?? entry.key, style: SText.bodySm.copyWith(color: SColors.text))),
              Text('${skin[entry.key] ?? ''}', style: SText.monoSm),
            ],
          ),
        ),
      );
    }
    return _Panel(title: 'Paleta', children: rows);
  }

  Widget _fontsCard() {
    final skin = style['pele'] as Json? ?? const {};
    final rows = <Widget>[];
    for (final entry in fontRoles.entries) {
      final font = '${skin[entry.key] ?? ''}';
      if (font.isEmpty || font == 'null') continue;
      rows.add(
        Padding(
          padding: const EdgeInsets.only(bottom: 6),
          child: Row(
            children: [
              Expanded(child: Text(entry.value, style: SText.bodySm)),
              Text(font, style: SText.labelLg),
            ],
          ),
        ),
      );
    }
    if (rows.isEmpty) rows.add(Text('Fontes padrão do kit', style: SText.bodySm));
    return _Panel(title: 'Tipografia', children: rows);
  }

  Widget _motionCard() {
    final motion = style['movimento'] as Json? ?? const {};
    final rhythm = motion['ritmo'] as List? ?? const [];
    final rows = <Widget>[
      _line('Curva', '${motion['curva'] ?? '—'}'),
      _line('Entrada', '${motion['entrada'] ?? '—'} • ${motion['entrada_s'] ?? '—'} s'),
      _line('Saída', '${motion['saida'] ?? '—'} • ${motion['saida_s'] ?? '—'} s'),
    ];
    if (rhythm.length == 2) rows.add(_line('Ritmo', '${rhythm[0]}–${rhythm[1]} s por mudança'));
    final banned = motion['proibidos'] as List? ?? const [];
    if (banned.isNotEmpty) {
      rows.add(const SizedBox(height: 4));
      rows.add(
        Wrap(
          spacing: 4,
          runSpacing: 4,
          children: [for (final b in banned) _Tag('sem $b', SColors.danger)],
        ),
      );
    }
    return _Panel(title: 'Movimento', children: rows);
  }

  Widget _triggersCard() {
    final triggers = style['gatilhos'] as List? ?? const [];
    final rows = <Widget>[];
    for (final item in triggers.take(8)) {
      final g = item as Json;
      final piece = '${g['peca'] ?? ''}';
      rows.add(_line('${g['nome'] ?? g['id']}', piece.isEmpty ? 'sem peça' : '→ $piece'));
    }
    if (triggers.length > 8) rows.add(Text('+ ${triggers.length - 8} gatilhos', style: SText.bodySm));
    if (rows.isEmpty) rows.add(Text('Nenhum gatilho', style: SText.bodySm));
    return _Panel(title: 'Gatilhos visuais', children: rows);
  }

  Widget _line(String label, String value) => Padding(
    padding: const EdgeInsets.only(bottom: 6),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Expanded(child: Text(label, style: SText.bodySm, maxLines: 1, overflow: TextOverflow.ellipsis)),
        const SizedBox(width: 8),
        Flexible(
          child: Text(
            value,
            style: SText.monoSm.copyWith(color: SColors.text),
            textAlign: TextAlign.end,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
          ),
        ),
      ],
    ),
  );
}

class _Panel extends StatelessWidget {
  const _Panel({required this.title, required this.children});

  final String title;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) => SCard(
    padding: const EdgeInsets.all(12),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [SectionLabel(title), ...children],
    ),
  );
}

class _Tag extends StatelessWidget {
  const _Tag(this.text, this.color);

  final String text;
  final Color color;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
    decoration: BoxDecoration(
      color: color.withValues(alpha: 0.12),
      borderRadius: BorderRadius.circular(999),
      border: Border.all(color: color.withValues(alpha: 0.5)),
    ),
    child: Text(text, style: SText.monoSm.copyWith(color: color)),
  );
}
