import 'package:agent_core/agent_core.dart';
import 'package:flutter/material.dart';

import '../api_esteira.dart';
import '../scene3d/scene3d_live.dart' show liveBuildsOf;
import '../ui/live_build.dart';
import '../ui/solumia.dart';

/// Motion piece being written by the LLM in the Factory (node `fabrica`), shown while it arrives: the card
/// (ficha) filling in, the palette appearing as colors are written, and the code typed line by line.
/// Nothing shows when no piece is being generated.
class PieceLiveBuild extends StatelessWidget {
  const PieceLiveBuild({super.key, required this.api});

  final ApiEsteira api;

  @override
  Widget build(BuildContext context) => Sondagem<List<dynamic>>(
    intervalo: const Duration(milliseconds: 700),
    carregar: () => api.liveBuild('fabrica'),
    construir: (context, items, _) {
      final lives = <LiveBuild>[];
      for (final live in liveBuildsOf(items)) {
        if (live.call != null) lives.add(live);
      }
      if (lives.isEmpty) return const SizedBox.shrink();
      return Padding(
        padding: const EdgeInsets.only(top: 12),
        child: Column(children: [for (final live in lives) _PieceLive(live: live)]),
      );
    },
  );
}

final _hex = RegExp(r'#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b');

/// Colors in the order they were written in the code: the palette the LLM is choosing.
List<Color> paletteOf(String code) {
  final seen = <String>{};
  final colors = <Color>[];
  for (final match in _hex.allMatches(code)) {
    var hex = match.group(0)!.substring(1).toLowerCase();
    if (hex.length == 3) hex = '${hex[0]}${hex[0]}${hex[1]}${hex[1]}${hex[2]}${hex[2]}';
    if (seen.add(hex)) colors.add(Color(int.parse('ff$hex', radix: 16)));
  }
  return colors;
}

class _PieceLive extends StatelessWidget {
  const _PieceLive({required this.live});

  final LiveBuild live;

  @override
  Widget build(BuildContext context) {
    final call = live.call!;
    final parsed = call.parsed;
    final data = parsed is Map ? parsed : const {};
    final js = '${data['peca_js'] ?? ''}';
    final css = '${data['peca_css'] ?? ''}';
    final card = data['ficha'];
    final hasCode = js.isNotEmpty || css.isNotEmpty;
    final writingJs = js.isNotEmpty && !data.containsKey('peca_css');
    final writingCss = data.containsKey('peca_css') && !data.containsKey('ficha');
    final palette = paletteOf('$js\n$css');
    Widget body;
    if (!hasCode && card == null) {
      body = parsed == null ? LiveCode(code: call.partial, label: 'RESPOSTA CHEGANDO') : JsonGrowView(value: parsed);
    } else {
      body = LayoutBuilder(
        builder: (context, box) {
          final code = Column(
            children: [
              if (js.isNotEmpty) LiveCode(code: js, label: 'PECA.JS', typing: writingJs),
              if (css.isNotEmpty) ...[
                const SizedBox(height: 8),
                LiveCode(code: css, label: 'PECA.CSS', typing: writingCss, lines: 8),
              ],
            ],
          );
          final side = Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('PEÇA', style: SText.labelSm),
              TypingText('${data['id'] ?? ''}', typing: js.isEmpty, style: SText.headline),
              const SizedBox(height: 12),
              SectionLabel('Paleta escolhida (${palette.length})'),
              Wrap(
                spacing: 6,
                runSpacing: 6,
                children: [
                  for (var i = 0; i < palette.length; i++) _Swatch(color: palette[i], newest: i == palette.length - 1),
                ],
              ),
              const SizedBox(height: 12),
              if (card != null) ...[const SectionLabel('Ficha'), JsonGrowView(value: card)],
              if ('${data['resumo'] ?? ''}'.isNotEmpty) ...[
                const SizedBox(height: 12),
                const SectionLabel('Resumo'),
                TypingText('${data['resumo']}', style: SText.bodySm.copyWith(color: SColors.text)),
              ],
            ],
          );
          if (box.maxWidth < 900) return Column(children: [side, const SizedBox(height: 12), code]);
          return Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(flex: 2, child: side),
              const SizedBox(width: 16),
              Expanded(flex: 3, child: code),
            ],
          );
        },
      );
    }
    return SCard(
      selected: true,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          LiveHeader(live: live, title: 'Peça de motion sendo escrita'),
          const SizedBox(height: 16),
          body,
        ],
      ),
    );
  }
}

class _Swatch extends StatelessWidget {
  const _Swatch({required this.color, required this.newest});

  final Color color;
  final bool newest;

  @override
  Widget build(BuildContext context) => TweenAnimationBuilder<double>(
    tween: Tween(begin: 0, end: 1),
    duration: const Duration(milliseconds: 360),
    curve: Curves.easeOutBack,
    builder: (context, t, child) => Transform.scale(scale: t, child: child),
    child: Container(
      width: 28,
      height: 28,
      decoration: BoxDecoration(
        color: color,
        borderRadius: BorderRadius.circular(6),
        border: Border.all(color: newest ? SColors.amber : SColors.border, width: newest ? 2 : 1),
      ),
    ),
  );
}
