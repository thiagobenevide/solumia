import 'package:agent_core/agent_core.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../api_esteira.dart';
import '../../models.dart';
import '../../ui/solumia.dart';
import '../util.dart';
import 'final_video.dart';

const titleLimit = 100;
const descriptionLimit = 5000;
const studioUrl = 'https://studio.youtube.com';

/// Episode and its upload kit, loaded together.
class _Delivery {
  const _Delivery(this.episode, this.kit);

  final Episode episode;
  final Json kit;
}

/// "Entrega" tab (reference screen 4): pre-publish checks, the final video and thumbnails on the left and,
/// on the right, the kit to copy and paste into YouTube Studio (title, description with sources).
class DeliveryTab extends StatelessWidget {
  const DeliveryTab({super.key, required this.api, required this.ep});

  final ApiEsteira api;
  final String ep;

  Future<_Delivery> _load() async {
    final results = await Future.wait<Object>([api.episode(ep), api.delivery(ep)]);
    return _Delivery(results[0] as Episode, results[1] as Json);
  }

  @override
  Widget build(BuildContext context) => Sondagem<_Delivery>(
    intervalo: const Duration(seconds: 10),
    carregar: _load,
    construir: (context, data, reload) => LayoutBuilder(
      builder: (context, box) {
        final left = _MediaColumn(api: api, episode: data.episode, kit: data.kit);
        final right = _Kit(api: api, ep: ep, kit: data.kit, reload: reload);
        final checks = _Checks(episode: data.episode, kit: data.kit);
        if (box.maxWidth < 1000) {
          return ListView(
            padding: sPagePadding(context),
            children: [checks, const SizedBox(height: 16), left, const SizedBox(height: 16), right],
          );
        }
        return ListView(
          padding: sPagePadding(context),
          children: [
            checks,
            const SizedBox(height: 16),
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(flex: 45, child: left),
                const SizedBox(width: 24),
                Expanded(flex: 55, child: right),
              ],
            ),
          ],
        );
      },
    ),
  );
}

/// The block of the description that lists the sources (`📚 Estudos e fontes…`), empty when there is none.
String sourcesBlock(String description) {
  final blocks = description.split('\n\n');
  for (final block in blocks) {
    if (block.contains('fontes')) return block.trim();
  }
  return '';
}

Future<void> copyText(BuildContext context, String text, String what) async {
  await Clipboard.setData(ClipboardData(text: text));
  if (!context.mounted) return;
  ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$what copiado')));
}

/// Pre-publish checks as pills: green when ready, amber when missing.
class _Checks extends StatelessWidget {
  const _Checks({required this.episode, required this.kit});

  final Episode episode;
  final Json kit;

  @override
  Widget build(BuildContext context) {
    final title = '${kit['titulo'] ?? ''}';
    final description = '${kit['descricao'] ?? ''}';
    final sources = (kit['fontes'] as num? ?? 0).toInt();
    final checks = <(String, bool)>[
      ('Render final pronto', kit['final'] == true),
      ('Render atualizado', !episode.prog.outdated),
      ('Descrição gerada', description.trim().isNotEmpty),
      ('Fontes na descrição ($sources)', sources > 0 && sourcesBlock(description).isNotEmpty),
      ('Thumbnail definida', kit['thumb'] != null),
      ('Título até $titleLimit caracteres', title.isNotEmpty && title.length <= titleLimit),
      ('Capítulos (${(kit['capitulos'] as List? ?? const []).length})', (kit['capitulos'] as List? ?? const []).length >= 3),
      ('Tags', effectiveTags(kit).isNotEmpty),
    ];
    var ready = 0;
    for (final (_, ok) in checks) {
      if (ok) ready++;
    }
    return SCard(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
      child: Wrap(
        spacing: 8,
        runSpacing: 8,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          Text('VERIFICAÇÕES • $ready de ${checks.length}', style: SText.labelSm),
          const SizedBox(width: 8),
          for (final (label, ok) in checks) _Pill(label: label, ok: ok),
        ],
      ),
    );
  }
}

class _Pill extends StatelessWidget {
  const _Pill({required this.label, required this.ok});

  final String label;
  final bool ok;

  @override
  Widget build(BuildContext context) {
    final color = ok ? SColors.success : SColors.amber;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: color.withValues(alpha: 0.5)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(ok ? Icons.check_circle : Icons.radio_button_unchecked, size: 14, color: color),
          const SizedBox(width: 6),
          Text(label, style: SText.bodySm.copyWith(color: color)),
        ],
      ),
    );
  }
}

/// Final video player and the thumbnails: the chosen one and the A/B slots.
class _MediaColumn extends StatelessWidget {
  const _MediaColumn({required this.api, required this.episode, required this.kit});

  final ApiEsteira api;
  final Episode episode;
  final Json kit;

  @override
  Widget build(BuildContext context) {
    final video = episode.video;
    final megabytes = (kit['final_bytes'] as num? ?? 0) / (1024 * 1024);
    final slots = kit['vagas'] as List? ?? const [];
    final chosen = kit['thumb'] as String?;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const SectionLabel('Vídeo final'),
        if (video == null)
          SCard(child: Text('Ainda sem final.mp4: rode a montagem ou o Estúdio.', style: SText.bodySm))
        else ...[
          VideoFinal(url: api.arquivo(video), vertical: episode.vertical),
          const SizedBox(height: 8),
          Text(
            '${episode.vertical ? '9:16' : '16:9'} • ${megabytes.toStringAsFixed(0)} MB • ${episode.modo}',
            style: SText.monoSm,
          ),
        ],
        const SizedBox(height: 24),
        const SectionLabel('Thumbnail • 1280 × 720'),
        Wrap(
          spacing: 12,
          runSpacing: 12,
          children: [
            if (chosen != null) _Thumb(url: api.arquivo(chosen), label: 'Escolhida', chosen: true),
            for (final s in slots)
              _Thumb(url: api.arquivo('${(s as Json)['url']}'), label: 'Vaga ${s['vaga']}', chosen: false),
          ],
        ),
        if (chosen == null && slots.isEmpty) Text('Nenhuma thumbnail: gere na aba Thumbs.', style: SText.bodySm),
      ],
    );
  }
}

class _Thumb extends StatelessWidget {
  const _Thumb({required this.url, required this.label, required this.chosen});

  final String url;
  final String label;
  final bool chosen;

  @override
  Widget build(BuildContext context) => SizedBox(
    width: 220,
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Container(
          decoration: BoxDecoration(
            borderRadius: sControlRadius,
            border: Border.all(color: chosen ? SColors.success : SColors.border, width: chosen ? 2 : 1),
          ),
          clipBehavior: Clip.antiAlias,
          child: AspectRatio(aspectRatio: 16 / 9, child: Image.network(url, fit: BoxFit.cover)),
        ),
        const SizedBox(height: 4),
        Row(
          children: [
            if (chosen) const Icon(Icons.check, size: 14, color: SColors.success),
            if (chosen) const SizedBox(width: 4),
            Text(label, style: SText.bodySm.copyWith(color: chosen ? SColors.success : SColors.textSecondary)),
          ],
        ),
      ],
    ),
  );
}

/// "Kit pronto para copiar e colar no YouTube": title and description with counters and copy buttons.
/// Tags in use: the saved ones (`publicacao.tags`) or, while none was saved, the suggested ones.
List<String> effectiveTags(Json kit) {
  final publication = kit['publicacao'] as Json? ?? const {};
  final source = publication['tags'] as List? ?? kit['tags_sugeridas'] as List? ?? const [];
  final tags = <String>[];
  for (final t in source) {
    tags.add('$t');
  }
  return tags;
}

/// "00:00 Introdução" lines, ready for the description.
String chaptersText(Json kit) {
  final lines = <String>[];
  for (final c in kit['capitulos'] as List? ?? const []) {
    lines.add('${(c as Json)['tempo']} ${c['nome']}');
  }
  return lines.join('\n');
}

const youtubeCategories = [
  'Ciência e tecnologia',
  'Educação',
  'Pessoas e blogs',
  'Entretenimento',
  'Notícias e política',
  'Instruções e estilo',
  'Filmes e animação',
  'Jogos',
  'Música',
  'Comédia',
  'Esportes',
  'Viagens e eventos',
  'Autos e veículos',
  'Animais de estimação e animais',
  'Organizações sem fins lucrativos e ativismo',
];

/// Right column: the kit to copy into YouTube Studio (title, description, chapters, tags), the publication
/// settings saved in `publicacao.json` (deadline, playlist, category, audience, schedule) and the final
/// "Marcar como publicado" action.
class _Kit extends StatefulWidget {
  const _Kit({required this.api, required this.ep, required this.kit, required this.reload});

  final ApiEsteira api;
  final String ep;
  final Json kit;
  final Future<void> Function() reload;

  @override
  State<_Kit> createState() => _KitState();
}

class _KitState extends State<_Kit> {
  final _tag = TextEditingController();
  final _playlist = TextEditingController();
  final _playlistFocus = FocusNode();

  Json get _publication => widget.kit['publicacao'] as Json? ?? const {};

  @override
  void initState() {
    super.initState();
    _playlist.text = '${_publication['playlist'] ?? ''}';
  }

  @override
  void didUpdateWidget(_Kit oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!_playlistFocus.hasFocus) _playlist.text = '${_publication['playlist'] ?? ''}';
  }

  @override
  void dispose() {
    _tag.dispose();
    _playlist.dispose();
    _playlistFocus.dispose();
    super.dispose();
  }

  Future<void> _save(Json fields, String done) async {
    await actionWithWarning(context, () async {
      await widget.api.savePublication(widget.ep, fields);
      return done;
    });
    await widget.reload();
  }

  void _addTag() {
    final text = _tag.text.trim();
    if (text.isEmpty) return;
    final tags = effectiveTags(widget.kit);
    tags.add(text);
    _tag.clear();
    _save({'tags': tags}, 'Tag adicionada');
  }

  void _removeTag(String tag) {
    final tags = effectiveTags(widget.kit);
    tags.remove(tag);
    _save({'tags': tags}, 'Tag removida');
  }

  Future<void> _pickDeadline() async {
    final current = DateTime.tryParse('${_publication['prazo'] ?? ''}') ?? DateTime.now();
    final day = await showDatePicker(
      context: context,
      initialDate: current,
      firstDate: DateTime(2020),
      lastDate: DateTime(2100),
    );
    if (day == null || !mounted) return;
    await _save({'prazo': _isoDay(day)}, 'Prazo salvo');
  }

  Future<void> _pickSchedule() async {
    final current = DateTime.tryParse('${_publication['agendamento'] ?? ''}') ?? DateTime.now();
    final day = await showDatePicker(
      context: context,
      initialDate: current,
      firstDate: DateTime(2020),
      lastDate: DateTime(2100),
    );
    if (day == null || !mounted) return;
    final time = await showTimePicker(context: context, initialTime: TimeOfDay.fromDateTime(current));
    if (time == null || !mounted) return;
    final moment = DateTime(day.year, day.month, day.day, time.hour, time.minute);
    await _save({'agendamento': '${_isoDay(moment)}T${_two(time.hour)}:${_two(time.minute)}:00'}, 'Agendamento salvo');
  }

  Future<void> _markPublished() async {
    final url = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Marcar como publicado'),
        content: TextField(
          controller: url,
          decoration: const InputDecoration(labelText: 'Link do vídeo no YouTube (opcional)'),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancelar')),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: SColors.success),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Marcar como publicado'),
          ),
        ],
      ),
    );
    final link = url.text.trim();
    url.dispose();
    if (ok != true || !mounted) return;
    await actionWithWarning(context, () async {
      await widget.api.markPublished(widget.ep, url: link);
      return 'Marcado como publicado';
    });
    await widget.reload();
  }

  Future<void> _unmarkPublished() async {
    await actionWithWarning(context, () async {
      await widget.api.unmarkPublished(widget.ep);
      return 'Publicação desfeita';
    });
    await widget.reload();
  }

  String _fullKit(String title, String description) {
    final parts = <String>[title, description.trim()];
    final chapters = chaptersText(widget.kit);
    if (chapters.isNotEmpty) parts.add(chapters);
    final tags = effectiveTags(widget.kit);
    if (tags.isNotEmpty) parts.add('Tags: ${tags.join(', ')}');
    return parts.join('\n\n');
  }

  @override
  Widget build(BuildContext context) {
    final title = '${widget.kit['titulo'] ?? ''}';
    final description = '${widget.kit['descricao'] ?? ''}';
    final sources = sourcesBlock(description);
    final chapters = chaptersText(widget.kit);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('Kit pronto para copiar e colar no YouTube', style: SText.titleMd),
        const SizedBox(height: 12),
        _Field(
          label: 'Título',
          count: title.length,
          limit: titleLimit,
          text: title.isEmpty ? 'Sem título no roteiro.' : title,
          onCopy: title.isEmpty ? null : () => copyText(context, title, 'Título'),
        ),
        const SizedBox(height: 12),
        _Field(
          label: 'Descrição completa com fontes',
          count: description.length,
          limit: descriptionLimit,
          text: description.trim().isEmpty ? 'Sem descricao.txt: ela sai na montagem.' : description.trim(),
          onCopy: description.trim().isEmpty ? null : () => copyText(context, description.trim(), 'Descrição'),
          extra: sources.isEmpty
              ? null
              : TextButton(onPressed: () => copyText(context, sources, 'Fontes'), child: const Text('Copiar só as fontes')),
        ),
        const SizedBox(height: 12),
        _Field(
          label: 'Capítulos / timestamps automáticos',
          count: (widget.kit['capitulos'] as List? ?? const []).length,
          limit: 0,
          text: chapters.isEmpty ? 'Sem capítulos: as Partes do roteiro ganham tempo quando a narração é alinhada.' : chapters,
          onCopy: chapters.isEmpty ? null : () => copyText(context, chapters, 'Capítulos'),
          extra: Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Text('O primeiro capítulo começa em 00:00; o YouTube pede ao menos 3, com 10 s ou mais.', style: SText.bodySm),
          ),
        ),
        const SizedBox(height: 12),
        _tagsCard(),
        const SizedBox(height: 12),
        _settingsCard(),
        const SizedBox(height: 16),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            OutlinedButton.icon(
              onPressed: () => copyText(context, _fullKit(title, description), 'Kit'),
              icon: const Icon(Icons.copy_all, size: 18),
              label: const Text('Copiar kit completo'),
            ),
            OutlinedButton.icon(
              onPressed: () => openUrl(context, studioUrl),
              icon: const Icon(Icons.open_in_new, size: 18),
              label: const Text('Abrir YouTube Studio'),
            ),
            _publishedAction(),
          ],
        ),
      ],
    );
  }

  Widget _tagsCard() {
    final tags = effectiveTags(widget.kit);
    final saved = _publication['tags'] != null;
    final used = tags.join(', ').length;
    return SCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(child: Text(saved ? 'TAGS & PALAVRAS-CHAVE' : 'TAGS SUGERIDAS', style: SText.labelSm)),
              Text('$used/500', style: SText.monoSm.copyWith(color: used > 500 ? SColors.danger : SColors.textSecondary)),
              IconButton(
                onPressed: tags.isEmpty ? null : () => copyText(context, tags.join(', '), 'Tags'),
                icon: const Icon(Icons.content_copy, size: 18),
                tooltip: 'Copiar',
                visualDensity: VisualDensity.compact,
              ),
            ],
          ),
          Wrap(
            spacing: 6,
            runSpacing: 6,
            children: [
              for (final t in tags)
                InputChip(label: Text(t), onDeleted: () => _removeTag(t), visualDensity: VisualDensity.compact),
            ],
          ),
          const SizedBox(height: 8),
          SizedBox(
            height: 40,
            child: TextField(
              controller: _tag,
              onSubmitted: (_) => _addTag(),
              decoration: InputDecoration(
                isDense: true,
                hintText: '+ adicionar tag',
                suffixIcon: IconButton(onPressed: _addTag, icon: const Icon(Icons.add, size: 18)),
              ),
            ),
          ),
          if (!saved && tags.isNotEmpty)
            TextButton(
              onPressed: () => _save({'tags': tags}, 'Tags salvas'),
              child: const Text('Usar as sugeridas'),
            ),
        ],
      ),
    );
  }

  Widget _settingsCard() {
    final publication = _publication;
    final deadline = DateTime.tryParse('${publication['prazo'] ?? ''}');
    final schedule = DateTime.tryParse('${publication['agendamento'] ?? ''}');
    final category = '${publication['categoria'] ?? ''}';
    final kids = publication['criancas'] as bool?;
    final late = daysLate(deadline);
    var deadlineText = 'sem prazo';
    if (deadline != null) deadlineText = deadlineLabel(deadline);
    if (late > 0) deadlineText = '$deadlineText • atrasado $late ${late == 1 ? 'dia' : 'dias'}';
    return SCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('CONFIGURAÇÕES DE PUBLICAÇÃO', style: SText.labelSm),
          const SizedBox(height: 12),
          _SettingRow(
            label: 'Prazo de entrega',
            child: Row(
              children: [
                Expanded(
                  child: Text(deadlineText, style: SText.labelLg.copyWith(color: late > 0 ? SColors.danger : SColors.text)),
                ),
                TextButton(onPressed: _pickDeadline, child: const Text('Escolher')),
                if (deadline != null)
                  IconButton(
                    onPressed: () => _save({'prazo': null}, 'Prazo removido'),
                    icon: const Icon(Icons.close, size: 16),
                    tooltip: 'Remover prazo',
                  ),
              ],
            ),
          ),
          _SettingRow(
            label: 'Playlist',
            child: SizedBox(
              height: 40,
              child: TextField(
                controller: _playlist,
                focusNode: _playlistFocus,
                onSubmitted: (v) => _save({'playlist': v.trim().isEmpty ? null : v.trim()}, 'Playlist salva'),
                decoration: const InputDecoration(isDense: true, hintText: 'Nome da playlist (Enter salva)'),
              ),
            ),
          ),
          _SettingRow(
            label: 'Categoria',
            child: DropdownButton<String>(
              isExpanded: true,
              value: youtubeCategories.contains(category) ? category : null,
              hint: const Text('Escolher categoria'),
              underline: const SizedBox.shrink(),
              items: [for (final c in youtubeCategories) DropdownMenuItem(value: c, child: Text(c))],
              onChanged: (v) => _save({'categoria': v}, 'Categoria salva'),
            ),
          ),
          _SettingRow(
            label: 'Público',
            child: Align(
              alignment: Alignment.centerLeft,
              child: SegmentedButton<bool>(
                showSelectedIcon: false,
                emptySelectionAllowed: true,
                segments: const [
                  ButtonSegment(value: false, label: Text('Não é para crianças')),
                  ButtonSegment(value: true, label: Text('Para crianças')),
                ],
                selected: kids == null ? const {} : {kids},
                onSelectionChanged: (v) {
                  if (v.isNotEmpty) _save({'criancas': v.first}, 'Público salvo');
                },
              ),
            ),
          ),
          _SettingRow(
            label: 'Agendamento',
            child: Row(
              children: [
                Expanded(
                  child: Text(
                    schedule == null
                        ? 'publicar na hora'
                        : '${deadlineLabel(schedule)} • ${_two(schedule.hour)}:${_two(schedule.minute)}',
                    style: SText.labelLg,
                  ),
                ),
                TextButton(onPressed: _pickSchedule, child: const Text('Escolher')),
                if (schedule != null)
                  IconButton(
                    onPressed: () => _save({'agendamento': null}, 'Agendamento removido'),
                    icon: const Icon(Icons.close, size: 16),
                    tooltip: 'Remover agendamento',
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _publishedAction() {
    final publishedAt = DateTime.tryParse('${_publication['publicado_em'] ?? ''}');
    if (publishedAt == null) {
      return FilledButton.icon(
        style: FilledButton.styleFrom(backgroundColor: SColors.success, foregroundColor: Colors.white),
        onPressed: _markPublished,
        icon: const Icon(Icons.check, size: 18),
        label: const Text('Marcar como publicado no YouTube'),
      );
    }
    final url = '${_publication['url'] ?? ''}';
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
      decoration: BoxDecoration(
        color: SColors.successContainer,
        borderRadius: sControlRadius,
        border: Border.all(color: SColors.success),
      ),
      child: Wrap(
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          const Icon(Icons.check_circle, size: 18, color: SColors.success),
          const SizedBox(width: 8),
          Text('Publicado em ${dayHour(publishedAt)}', style: SText.labelLg.copyWith(color: SColors.success)),
          if (url.isNotEmpty)
            TextButton(onPressed: () => openUrl(context, url), child: const Text('Abrir vídeo')),
          TextButton(onPressed: _unmarkPublished, child: const Text('Desfazer')),
        ],
      ),
    );
  }
}

String _two(int n) => n.toString().padLeft(2, '0');

String _isoDay(DateTime day) => '${day.year}-${_two(day.month)}-${_two(day.day)}';

class _SettingRow extends StatelessWidget {
  const _SettingRow({required this.label, required this.child});

  final String label;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    // phone: label above the control, so wide controls (segmented buttons) keep the full card width
    if (isPhone(context)) {
      return Padding(
        padding: const EdgeInsets.only(bottom: 12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          spacing: 4,
          children: [Text(label, style: SText.bodySm), child],
        ),
      );
    }
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Row(
        children: [
          SizedBox(width: 130, child: Text(label, style: SText.bodySm)),
          Expanded(child: child),
        ],
      ),
    );
  }
}

class _Field extends StatelessWidget {
  const _Field({
    required this.label,
    required this.count,
    required this.limit,
    required this.text,
    required this.onCopy,
    this.extra,
  });

  final String label;
  final int count;
  final int limit;
  final String text;
  final VoidCallback? onCopy;
  final Widget? extra;

  @override
  Widget build(BuildContext context) => SCard(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Expanded(child: Text(label.toUpperCase(), style: SText.labelSm)),
            Text(
              limit > 0 ? '$count/$limit' : '$count',
              style: SText.monoSm.copyWith(color: limit > 0 && count > limit ? SColors.danger : SColors.textSecondary),
            ),
            IconButton(
              onPressed: onCopy,
              icon: const Icon(Icons.content_copy, size: 18),
              tooltip: 'Copiar',
              visualDensity: VisualDensity.compact,
            ),
          ],
        ),
        Container(
          width: double.infinity,
          padding: const EdgeInsets.all(12),
          constraints: const BoxConstraints(maxHeight: 320),
          decoration: BoxDecoration(
            color: SColors.recessed,
            borderRadius: sControlRadius,
            border: Border.all(color: SColors.border),
          ),
          child: SingleChildScrollView(
            child: SelectableText(text, style: SText.bodySm.copyWith(color: SColors.text, height: 1.5)),
          ),
        ),
        ?extra,
      ],
    ),
  );
}
