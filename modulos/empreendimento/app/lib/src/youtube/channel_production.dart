import 'package:agent_core/agent_core.dart';
import 'package:flutter/material.dart';

import '../api_esteira.dart';
import '../models.dart';
import '../screens/episode/episode_screen.dart';
import '../studio/style_screen.dart';
import '../ui/solumia.dart';
import 'channel_card.dart';
import 'youtube_api.dart' show Doc;

/// Shorts have the id ending in `x` (`canal-NNNx`).
bool isShort(EpisodeSummary e) => e.id.endsWith('x');

/// "Produção de Vídeos" layer of a channel (reference screen 2): format filters and search, the videos in
/// production as cards (thumbnail, episode, stage, progress, "Abrir funil"), the finished ones collapsed, and
/// the channel summary on the right (palette, style, collections).
class ChannelProductionView extends StatefulWidget {
  const ChannelProductionView({
    super.key,
    required this.esteira,
    required this.slug,
    required this.channel,
    required this.schema,
    required this.style,
  });

  final ApiEsteira esteira;
  final String slug;
  final Doc channel;
  final Doc schema;
  final Json? style;

  @override
  State<ChannelProductionView> createState() => _ChannelProductionViewState();
}

class _ChannelProductionViewState extends State<ChannelProductionView> {
  String _format = 'todos';
  String _query = '';
  bool _showDone = false;

  @override
  Widget build(BuildContext context) => Sondagem<List<EpisodeSummary>>(
    intervalo: const Duration(seconds: 5),
    carregar: () => widget.esteira.episodes(channel: widget.slug),
    construir: (context, episodes, _) => LayoutBuilder(
      builder: (context, box) {
        final main = _main(episodes);
        final side = _ChannelSummary(
          esteira: widget.esteira,
          channel: widget.channel,
          schema: widget.schema,
          style: widget.style,
        );
        if (box.maxWidth < 1000) {
          return ListView(padding: sPagePadding(context), children: [main, const SizedBox(height: 24), side]);
        }
        return Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(
              flex: 72,
              child: ListView(padding: sPagePadding(context), children: [main]),
            ),
            SizedBox(
              width: box.maxWidth * 0.28,
              child: ListView(padding: const EdgeInsets.fromLTRB(0, 24, 24, 24), children: [side]),
            ),
          ],
        );
      },
    ),
  );

  Widget _main(List<EpisodeSummary> episodes) {
    var longs = 0, shorts = 0;
    for (final e in episodes) {
      if (isShort(e)) {
        shorts++;
      } else {
        longs++;
      }
    }
    final open = <EpisodeSummary>[];
    final done = <EpisodeSummary>[];
    final query = _query.toLowerCase();
    for (final e in episodes) {
      if (_format == 'longos' && isShort(e)) continue;
      if (_format == 'shorts' && !isShort(e)) continue;
      if (query.isNotEmpty && !'${e.numero} ${e.titulo}'.toLowerCase().contains(query)) continue;
      if (e.prog.finalReady) {
        done.add(e);
      } else {
        open.add(e);
      }
    }
    open.sort(compareByDeadline);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Wrap(
          spacing: 8,
          runSpacing: 8,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            for (final (id, label) in [
              ('todos', 'Todos (${episodes.length})'),
              ('longos', 'Vídeos 16:9 ($longs)'),
              ('shorts', 'Shorts 9:16 ($shorts)'),
            ])
              FilterChip(
                label: Text(label),
                selected: _format == id,
                showCheckmark: _format == id,
                onSelected: (_) => setState(() => _format = id),
              ),
            SizedBox(
              width: 240,
              height: 40,
              child: TextField(
                onChanged: (v) => setState(() => _query = v),
                decoration: const InputDecoration(
                  isDense: true,
                  prefixIcon: Icon(Icons.search, size: 18),
                  hintText: 'Buscar vídeo…',
                ),
              ),
            ),
          ],
        ),
        const SizedBox(height: 20),
        Row(
          children: [
            Text('Em produção (${open.length})', style: SText.titleMd),
            const SizedBox(width: 8),
            Flexible(child: Text('por prazo de entrega', style: SText.bodySm, overflow: TextOverflow.ellipsis)),
          ],
        ),
        const SizedBox(height: 12),
        if (open.isEmpty) Text('Nenhum vídeo em produção.', style: SText.bodySm),
        LayoutBuilder(
          builder: (context, box) {
            final columns = box.maxWidth >= 900 ? 3 : (box.maxWidth >= 560 ? 2 : 1);
            final width = (box.maxWidth - 16 * (columns - 1)) / columns;
            return Wrap(
              spacing: 16,
              runSpacing: 16,
              children: [
                for (final e in open)
                  SizedBox(
                    width: width,
                    child: VideoCard(api: widget.esteira, episode: e),
                  ),
              ],
            );
          },
        ),
        const SizedBox(height: 20),
        InkWell(
          onTap: () => setState(() => _showDone = !_showDone),
          child: Row(
            children: [
              Text('Prontos (${done.length})', style: SText.titleMd),
              Icon(_showDone ? Icons.expand_more : Icons.chevron_right, color: SColors.textSecondary),
            ],
          ),
        ),
        if (_showDone) ...[
          const SizedBox(height: 12),
          Wrap(
            spacing: 16,
            runSpacing: 16,
            children: [
              for (final e in done)
                SizedBox(
                  width: 280,
                  child: VideoCard(api: widget.esteira, episode: e),
                ),
            ],
          ),
        ],
      ],
    );
  }
}

/// One video of the channel: thumbnail (or the format placeholder), episode code, title, current stage,
/// progress and the way into its funnel.
class VideoCard extends StatelessWidget {
  const VideoCard({super.key, required this.api, required this.episode});

  final ApiEsteira api;
  final EpisodeSummary episode;

  @override
  Widget build(BuildContext context) {
    final e = episode;
    final short = isShort(e);
    final error = e.prog.erro;
    final stage = e.prog.finalReady
        ? 'Pronto • final.mp4'
        : (e.prog.rodando != null ? 'Rodando: ${e.prog.rodando}' : 'Etapa ${e.prog.doneSteps + 1} de ${e.prog.total}');
    return InkWell(
      borderRadius: sCardRadius,
      onTap: () => _open(context),
      child: SCard(
        padding: EdgeInsets.zero,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            ClipRRect(
              borderRadius: const BorderRadius.vertical(top: Radius.circular(12)),
              child: AspectRatio(
                aspectRatio: 16 / 9,
                child: Stack(
                  fit: StackFit.expand,
                  children: [
                    e.thumbs.isEmpty
                        ? Container(
                            color: SColors.recessed,
                            child: Icon(
                              short ? Icons.crop_portrait : Icons.crop_16_9,
                              size: 40,
                              color: SColors.textDisabled,
                            ),
                          )
                        : Image.network(api.arquivo(e.thumbs.first.url), fit: BoxFit.cover),
                    Positioned(
                      left: 8,
                      top: 8,
                      child: _Badge(short ? '9:16 Short' : '16:9 Longo', short ? Icons.crop_portrait : Icons.crop_16_9),
                    ),
                  ],
                ),
              ),
            ),
            Padding(
              padding: const EdgeInsets.all(12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(short ? 'Short #${e.numero}' : 'Ep #${e.numero}', style: SText.monoSm),
                  const SizedBox(height: 2),
                  Text(
                    e.titulo.isEmpty ? e.id : e.titulo,
                    style: SText.labelLg.copyWith(fontWeight: FontWeight.w600),
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                  ),
                  const SizedBox(height: 8),
                  Row(
                    children: [
                      if (e.prog.rodando != null) ...[
                        const SizedBox(
                          width: 12,
                          height: 12,
                          child: CircularProgressIndicator(strokeWidth: 1.5, color: SColors.amber),
                        ),
                        const SizedBox(width: 6),
                      ],
                      if (error != null) ...[
                        const Icon(Icons.warning_amber_rounded, size: 14, color: SColors.danger),
                        const SizedBox(width: 4),
                      ],
                      Expanded(
                        child: Text(
                          error ?? stage,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: SText.bodySm.copyWith(
                            color: error != null
                                ? SColors.danger
                                : (e.prog.rodando != null ? SColors.amber : SColors.textSecondary),
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  ClipRRect(
                    borderRadius: BorderRadius.circular(999),
                    child: LinearProgressIndicator(
                      value: e.prog.fraction,
                      minHeight: 3,
                      backgroundColor: SColors.border,
                      color: e.prog.finalReady ? SColors.success : SColors.primary,
                    ),
                  ),
                  Row(
                    children: [
                      Expanded(child: _Deadline(episode: e)),
                      TextButton(onPressed: () => _open(context), child: const Text('Abrir funil →')),
                    ],
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  void _open(BuildContext context) => abrirTela(
    context,
    (_) => EpisodeScreen(api: api, ep: episode.id, titulo: episode.titulo),
    titulo: episode.titulo.isEmpty ? episode.id : episode.titulo,
    icone: Icons.movie_outlined,
  );
}

/// "Entrega: sex, 12 dez"; red with the days late when the deadline passed and the video is not ready.
class _Deadline extends StatelessWidget {
  const _Deadline({required this.episode});

  final EpisodeSummary episode;

  @override
  Widget build(BuildContext context) {
    final deadline = episode.prazo;
    if (deadline == null) return Text('sem prazo', style: SText.bodySm);
    final late = episode.prog.finalReady ? 0 : daysLate(deadline);
    final color = late > 0 ? SColors.danger : SColors.textSecondary;
    return Row(
      children: [
        Icon(late > 0 ? Icons.warning_amber_rounded : Icons.calendar_today, size: 14, color: color),
        const SizedBox(width: 4),
        Flexible(
          child: Text(
            late > 0 ? 'Atrasado $late ${late == 1 ? 'dia' : 'dias'}' : 'Entrega: ${deadlineLabel(deadline)}',
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: SText.bodySm.copyWith(color: color),
          ),
        ),
      ],
    );
  }
}

class _Badge extends StatelessWidget {
  const _Badge(this.text, this.icon);

  final String text;
  final IconData icon;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
    decoration: BoxDecoration(color: Colors.black.withValues(alpha: 0.55), borderRadius: BorderRadius.circular(4)),
    child: Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(icon, size: 12, color: Colors.white),
        const SizedBox(width: 4),
        Text(text, style: SText.monoSm.copyWith(color: Colors.white)),
      ],
    ),
  );
}

/// Right column: "Resumo & estrutura do canal" — palette of the style, style versions and formats, the
/// vault collections and the way into the style studio.
class _ChannelSummary extends StatelessWidget {
  const _ChannelSummary({required this.esteira, required this.channel, required this.schema, required this.style});

  final ApiEsteira esteira;
  final Doc channel;
  final Doc schema;
  final Json? style;

  @override
  Widget build(BuildContext context) {
    final styles = style?['estilos'] as List? ?? const [];
    final counts = channel['colecoes'] as Doc? ?? const {};
    return SCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const SectionLabel('Resumo & estrutura do canal'),
          const SizedBox(height: 4),
          Text('Paleta ativa', style: SText.labelLg),
          const SizedBox(height: 8),
          if (styles.isEmpty) Text('Sem estilo no Estúdio.', style: SText.bodySm),
          for (final s in styles) ...[
            _PaletteRow(style: s as Json),
            const SizedBox(height: 8),
          ],
          const Divider(height: 24),
          Text('Estilos', style: SText.labelLg),
          const SizedBox(height: 8),
          for (final s in styles)
            Padding(
              padding: const EdgeInsets.only(bottom: 6),
              child: Row(
                children: [
                  Icon(
                    (s as Json)['travado'] == true ? Icons.lock_outline : Icons.brush_outlined,
                    size: 16,
                    color: SColors.textSecondary,
                  ),
                  const SizedBox(width: 6),
                  Expanded(child: Text('${s['nome']} • v${s['versao']}', style: SText.bodySm.copyWith(color: SColors.text))),
                  Text('${s['modo']} • ${(s['formatos'] as List? ?? const []).join(' ')}', style: SText.monoSm),
                ],
              ),
            ),
          const Divider(height: 24),
          Text('Estrutura no cofre', style: SText.labelLg),
          const SizedBox(height: 8),
          for (final col in schema['colecoes'] as List? ?? const [])
            Padding(
              padding: const EdgeInsets.only(bottom: 4),
              child: Row(
                children: [
                  Expanded(child: Text('${col['nome']}', style: SText.bodySm.copyWith(color: SColors.text))),
                  Text('${(counts[col['id']] as Doc?)?['total'] ?? 0}', style: SText.monoSm),
                ],
              ),
            ),
          if (styles.isNotEmpty) ...[
            const SizedBox(height: 12),
            TextButton(
              onPressed: () => abrirTela(
                context,
                (_) => StyleScreen(api: esteira, id: (styles.first as Json)['id'] as String),
                titulo: 'Estúdio de Estilo',
                icone: Icons.palette_outlined,
              ),
              child: const Text('Editar Estúdio de Estilo →'),
            ),
          ],
        ],
      ),
    );
  }
}

class _PaletteRow extends StatelessWidget {
  const _PaletteRow({required this.style});

  final Json style;

  @override
  Widget build(BuildContext context) {
    final swatches = <(String, Object?)>[('fundo', style['fundo']), ('destaque', style['destaque'])];
    return Wrap(
      spacing: 8,
      runSpacing: 8,
      children: [
        for (final (label, value) in swatches)
          if (hexColor(value) != null)
            Tooltip(
              message: label,
              child: Container(
                padding: const EdgeInsets.fromLTRB(4, 4, 8, 4),
                decoration: BoxDecoration(
                  color: SColors.recessed,
                  borderRadius: sControlRadius,
                  border: Border.all(color: SColors.border),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Container(
                      width: 20,
                      height: 20,
                      decoration: BoxDecoration(color: hexColor(value), borderRadius: BorderRadius.circular(4)),
                    ),
                    const SizedBox(width: 6),
                    Text('$value', style: SText.monoSm),
                  ],
                ),
              ),
            ),
      ],
    );
  }
}
