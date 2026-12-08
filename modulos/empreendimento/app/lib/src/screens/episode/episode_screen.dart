import 'package:flutter/material.dart';

import '../../api_esteira.dart';
import 'scenes_tab.dart';
import 'cuts_tab.dart';
import 'delivery_tab.dart';
import '../../ui/solumia.dart';
import 'funnel.dart';
import 'general_tab.dart';
import 'graphics_tab.dart';
import 'script_tab.dart';
import 'thumbs_tab.dart';

/// One episode: the funnel of its whole path on top, then the same tabs as the panel (general,
/// script, cuts, scenes, graphics and thumbnails).
class EpisodeScreen extends StatelessWidget {
  const EpisodeScreen({super.key, required this.api, required this.ep, required this.titulo});

  final ApiEsteira api;
  final String ep;
  final String titulo;

  @override
  Widget build(BuildContext context) => Theme(
    data: solumiaTheme(),
    child: DefaultTabController(
      length: 7,
      child: Scaffold(
        appBar: AppBar(
          toolbarHeight: 72,
          title: _Header(ep: ep, titulo: titulo),
          bottom: const TabBar(
            isScrollable: true,
            tabAlignment: TabAlignment.start,
            tabs: [
              Tab(text: 'Geral'),
              Tab(text: 'Roteiro'),
              Tab(text: 'Cortes'),
              Tab(text: 'Cenas'),
              Tab(text: 'Gráficos'),
              Tab(text: 'Thumbs'),
              Tab(text: 'Entrega'),
            ],
          ),
        ),
        body: Column(
          children: [
            EpisodeFunnel(api: api, ep: ep),
            Expanded(
              child: TabBarView(
                children: [
                  GeneralTab(api: api, ep: ep),
                  ScriptTab(api: api, ep: ep),
                  CutsTab(api: api, ep: ep),
                  ScenesTab(api: api, ep: ep),
                  GraphicsTab(api: api, ep: ep),
                  ThumbsTab(api: api, ep: ep),
                  DeliveryTab(api: api, ep: ep),
                ],
              ),
            ),
          ],
        ),
      ),
    ),
  );
}

/// Breadcrumb "canal / Ep #NNN", title and the format chip (Shorts have the id ending in `x`).
class _Header extends StatelessWidget {
  const _Header({required this.ep, required this.titulo});

  final String ep;
  final String titulo;

  @override
  Widget build(BuildContext context) {
    final dash = ep.lastIndexOf('-');
    final channel = dash > 0 ? ep.substring(0, dash) : ep;
    final number = dash > 0 ? ep.substring(dash + 1) : '';
    final short = ep.endsWith('x');
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('YouTube / $channel / ${short ? 'Short' : 'Ep'} #$number', style: SText.bodySm),
        const SizedBox(height: 2),
        Row(
          children: [
            Flexible(
              child: Text(titulo.isEmpty ? ep : titulo, style: sHeadlineOf(context), overflow: TextOverflow.ellipsis),
            ),
            const SizedBox(width: 12),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(999),
                border: Border.all(color: SColors.borderStrong),
              ),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(short ? Icons.crop_portrait : Icons.crop_16_9, size: 14, color: SColors.textSecondary),
                  const SizedBox(width: 4),
                  Text(short ? '9:16 Short' : '16:9 Longo', style: SText.monoSm),
                ],
              ),
            ),
          ],
        ),
      ],
    );
  }
}
