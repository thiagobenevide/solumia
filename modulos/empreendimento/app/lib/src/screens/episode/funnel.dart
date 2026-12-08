import 'package:agent_core/agent_core.dart';
import 'package:flutter/material.dart';

import '../../api_esteira.dart';
import '../../models.dart';

/// Horizontal funnel of the episode's whole path: demand → ideas → research → script →
/// fact-check → policy → production → final video. Each step is a chevron colored by its state;
/// a pending step shows the command that fills it.
class EpisodeFunnel extends StatelessWidget {
  const EpisodeFunnel({super.key, required this.api, required this.ep});

  final ApiEsteira api;
  final String ep;

  @override
  Widget build(BuildContext context) => Sondagem<List<FunnelStep>>(
    intervalo: const Duration(seconds: 5),
    carregar: () => api.funnel(ep),
    construir: (context, steps, _) => SizedBox(
      height: 64,
      child: ListView.builder(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
        itemCount: steps.length,
        itemBuilder: (context, index) => _FunnelChevron(
          step: steps[index],
          first: index == 0,
          number: index + 1,
        ),
      ),
    ),
  );
}

Color funnelColor(ColorScheme scheme, String status) {
  switch (status) {
    case 'ok':
      return corDoEstado(scheme, 'ok');
    case 'running':
      return corDoEstado(scheme, 'rodando');
    case 'error':
      return corDoEstado(scheme, 'erro');
    case 'warn':
      return Colors.orange;
  }
  return scheme.surfaceContainerHighest;
}

IconData funnelIcon(String status) {
  switch (status) {
    case 'ok':
      return Icons.check_circle;
    case 'running':
      return Icons.autorenew;
    case 'error':
      return Icons.error;
    case 'warn':
      return Icons.warning_amber;
  }
  return Icons.radio_button_unchecked;
}

class _FunnelChevron extends StatelessWidget {
  const _FunnelChevron({required this.step, required this.first, required this.number});

  final FunnelStep step;
  final bool first;
  final int number;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final pending = step.status == 'pending';
    final background = funnelColor(scheme, step.status);
    final foreground = pending ? scheme.onSurfaceVariant : Colors.white;
    return Tooltip(
      message: step.detail.isEmpty ? step.nome : '${step.nome}: ${step.detail}',
      child: ClipPath(
        clipper: _ChevronClipper(first: first),
        child: Container(
          width: 168,
          color: background,
          padding: EdgeInsets.fromLTRB(first ? 12 : 24, 4, 18, 4),
          child: Row(
            children: [
              Icon(funnelIcon(step.status), size: 18, color: foreground),
              const SizedBox(width: 6),
              Expanded(
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      '$number. ${step.nome}',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(color: foreground, fontWeight: FontWeight.w600, fontSize: 12),
                    ),
                    if (step.detail.isNotEmpty)
                      Text(
                        step.detail,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(color: foreground, fontSize: 11),
                      ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// Arrow shape: notch on the left (except the first step) and point on the right.
class _ChevronClipper extends CustomClipper<Path> {
  const _ChevronClipper({required this.first});

  final bool first;
  static const double point = 14;

  @override
  Path getClip(Size size) {
    final path = Path()
      ..moveTo(0, 0)
      ..lineTo(size.width - point, 0)
      ..lineTo(size.width, size.height / 2)
      ..lineTo(size.width - point, size.height)
      ..lineTo(0, size.height);
    if (!first) {
      path.lineTo(point, size.height / 2);
    }
    path.close();
    return path;
  }

  @override
  bool shouldReclip(_ChevronClipper oldClipper) => oldClipper.first != first;
}
