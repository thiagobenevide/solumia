import 'package:agent_core/agent_core.dart';
import 'package:flutter/material.dart';

import '../../api_esteira.dart';
import '../../models.dart';
import '../../ui/layer_funnel.dart';
import '../../ui/solumia.dart';

/// Horizontal funnel of the episode's whole path: demand → ideas → research → script → fact-check →
/// policy → production → final video, tapered from the first to the last stage. The first stage that is
/// not done is the active one (scaled, glowing, with the caret); a running stage keeps its packets flowing.
class EpisodeFunnel extends StatelessWidget {
  const EpisodeFunnel({super.key, required this.api, required this.ep});

  final ApiEsteira api;
  final String ep;

  @override
  Widget build(BuildContext context) => Sondagem<List<FunnelStep>>(
    intervalo: const Duration(seconds: 5),
    carregar: () => api.funnel(ep),
    construir: (context, steps, _) => Padding(
      padding: EdgeInsets.fromLTRB(sGutter(context), 12, sGutter(context), 8),
      child: LayerFunnel(layers: layersOf(steps), maxHeight: 104, minHeight: 52, minLayerWidth: 140),
    ),
  );
}

List<FunnelLayer> layersOf(List<FunnelStep> steps) {
  var active = -1;
  for (var i = 0; i < steps.length && active < 0; i++) {
    if (steps[i].status != 'ok') active = i;
  }
  final layers = <FunnelLayer>[];
  for (var i = 0; i < steps.length; i++) {
    final step = steps[i];
    var state = layerStateOf(step.status);
    if (i == active && state == LayerState.pending) state = LayerState.active;
    layers.add(FunnelLayer(title: step.nome, detail: step.detail.isEmpty ? 'aguardando' : step.detail, state: state));
  }
  return layers;
}
