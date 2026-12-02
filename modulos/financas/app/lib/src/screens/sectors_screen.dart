import 'dart:async';

import 'package:agent_arquivos/agent_arquivos.dart';
import 'package:agent_core/agent_core.dart';
import 'package:flutter/material.dart';

import '../finance_api.dart';
import '../format.dart';
import 'common.dart';
import 'impact_map_screen.dart';
import 'market_screen.dart';

const _allSectors = '';
const _refreshEvery = Duration(minutes: 10);
const _retryWhilePreparing = Duration(seconds: 30);

/// Indicator → (column label, higher is better). Compared with the sector median: green when better.
const _compared = {
  'roe': ('ROE', true),
  'margem_liquida': ('Mg. líq.', true),
  'margem_ebitda': ('Mg. EBITDA', true),
  'divida_liquida_ebitda': ('Dív./EBITDA', false),
  'liquidez_corrente': ('Liq. corr.', true),
  'cresc_receita': ('Cresc. rec.', true),
  'cresc_lucro': ('Cresc. lucro', true),
  'pl': ('P/L', false),
  'pvp': ('P/VP', false),
  'dy': ('DY', true),
  'desconto_pct': ('Desc. justo', true),
};

/// Percent indicators (the rest are multiples).
const _percent = {'roe', 'margem_liquida', 'margem_ebitda', 'cresc_receita', 'cresc_lucro', 'dy', 'desconto_pct'};

double? _nn(dynamic v) => (v as num?)?.toDouble();

String _compact(num? v) {
  if (v == null) return '—';
  final a = v.abs();
  if (a >= 1e9) return 'R\$ ${number(v / 1e9, decimals: 1)} bi';
  if (a >= 1e6) return 'R\$ ${number(v / 1e6, decimals: 1)} mi';
  if (a >= 1e3) return 'R\$ ${number(v / 1e3, decimals: 0)} mil';
  return currency(v);
}

String _indicator(String key, dynamic v) {
  final value = _nn(v);
  if (value == null) return '—';
  if (_percent.contains(key)) return pct(value);
  return number(value);
}

/// Company logo (PNG converted by the server) with the ticker initials while loading or when missing.
Widget _logo(FinanceApi api, String ticker, double size) {
  final initials = Text(ticker.length > 4 ? ticker.substring(0, 4) : ticker,
      style: TextStyle(fontSize: size * 0.28, fontWeight: FontWeight.bold));
  return SizedBox(
    width: size,
    height: size,
    child: LogoImage(image: api.logo(ticker), size: size, fallback: Center(child: initials)),
  );
}

Color opinionColor(String? opinion) => switch (opinion) {
  'comprar' => Colors.green,
  'comprar com cautela' => Colors.lightGreen,
  'aguardar' => Colors.orange,
  'não comprar' => Colors.red,
  _ => Colors.grey,
};

/// Opportunities by sector: every listed company scored by objective CVM indicators and the discount to
/// the Graham/Bazin fair price, the top 10 of each sector, the competitors and the sector median, so the
/// companies are compared by structure and line of business. Refreshes with the market every 10 minutes.
class SectorsScreen extends StatefulWidget {
  const SectorsScreen({super.key, required this.api, this.files});

  final FinanceApi api;
  final FilesApi? files;

  @override
  State<SectorsScreen> createState() => _SectorsScreenState();
}

class _SectorsScreenState extends State<SectorsScreen> with AutomaticKeepAliveClientMixin {
  late Future<Doc> _data = _load();
  Timer? _timer;
  String _sector = _allSectors;

  @override
  bool get wantKeepAlive => true;

  @override
  void initState() {
    super.initState();
    _timer = Timer.periodic(_refreshEvery, (_) => _reload());
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  Future<Doc> _load() async {
    final d = await widget.api.sectorRanking();
    final waiting = d['preparando'] == true && (d['setores'] as List).isEmpty;
    if (waiting) Timer(_retryWhilePreparing, _reload);
    return d;
  }

  void _reload() {
    if (!mounted) return;
    setState(() { _data = _load(); });
  }

  void _open(String ticker) =>
      abrirTela<void>(context, (_) => AssetScreen(api: widget.api, files: widget.files, query: ticker));

  @override
  Widget build(BuildContext context) {
    super.build(context);
    return Waiting(
      future: _data,
      reload: _reload,
      construir: (d) {
        final sectors = [for (final s in d['setores'] as List) s as Doc];
        if (sectors.isEmpty) return _Preparing(data: d, reload: _reload);
        final selected = sectors.where((s) => s['setor'] == _sector).firstOrNull;
        return ListView(
          padding: const EdgeInsets.all(8),
          children: [
            _Header(data: d, sectors: sectors, sector: _sector, onSector: (s) => setState(() => _sector = s), reload: _reload),
            if (selected == null)
              _Overview(api: widget.api, sectors: sectors, onSector: (s) => setState(() => _sector = s), onOpen: _open),
            if (selected != null) ...[
              _TopList(api: widget.api, sector: selected, onOpen: _open),
              _Comparison(api: widget.api, sector: selected, onOpen: _open),
            ],
          ],
        );
      },
    );
  }
}

class _Preparing extends StatelessWidget {
  const _Preparing({required this.data, required this.reload});

  final Doc data;
  final VoidCallback reload;

  @override
  Widget build(BuildContext context) => Center(
    child: Padding(
      padding: const EdgeInsets.all(24),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (data['preparando'] == true) const CircularProgressIndicator(),
          const SizedBox(height: 16),
          Text(
            data['preparando'] == true
                ? 'Lendo os balanços de todas as empresas na CVM. Na primeira vez do dia leva alguns minutos; '
                    'a página atualiza sozinha.'
                : 'Sem dados de mercado agora.',
            textAlign: TextAlign.center,
          ),
          TextButton.icon(onPressed: reload, icon: const Icon(Icons.refresh), label: const Text('Atualizar')),
        ],
      ),
    ),
  );
}

class _Header extends StatelessWidget {
  const _Header({required this.data, required this.sectors, required this.sector, required this.onSector, required this.reload});

  final Doc data;
  final List<Doc> sectors;
  final String sector;
  final ValueChanged<String> onSector;
  final VoidCallback reload;

  String _status() {
    final parts = <String>[];
    final updated = data['cotacoes_em'] as String?;
    if (updated != null) parts.add('cotações de ${updated.replaceFirst('T', ' ')}');
    if (data['sem_cotacoes'] == true) parts.add('sem cotações da B3 agora');
    if (data['preparando'] == true) parts.add('atualizando os balanços da CVM');
    parts.add('atualiza a cada 10 min');
    return parts.join(' · ');
  }

  @override
  Widget build(BuildContext context) {
    final small = Theme.of(context).textTheme.bodySmall;
    return Section(
      title: 'Oportunidades por setor',
      subtitle: _status(),
      stocks: [IconButton(tooltip: 'Atualizar', onPressed: reload, icon: const Icon(Icons.refresh))],
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          DropdownMenu<String>(
            initialSelection: sector,
            enableFilter: true,
            requestFocusOnTap: true,
            width: 420,
            label: const Text('Setor'),
            onSelected: (s) => onSector(s ?? _allSectors),
            dropdownMenuEntries: [
              const DropdownMenuEntry(value: _allSectors, label: 'Todos os setores (panorama)'),
              for (final s in sectors)
                DropdownMenuEntry(value: s['setor'] as String, label: '${s['setor']} (${s['total']})'),
            ],
          ),
          const SizedBox(height: 8),
          Text('${data['regras']}', style: small),
        ],
      ),
    );
  }
}

/// Every sector in one table: its best opportunity and the sector median, for the market view.
class _Overview extends StatelessWidget {
  const _Overview({required this.api, required this.sectors, required this.onSector, required this.onOpen});

  final FinanceApi api;
  final List<Doc> sectors;
  final ValueChanged<String> onSector;
  final ValueChanged<String> onOpen;

  DataRow _row(Doc s) {
    final best = (s['empresas'] as List).first as Doc;
    final median = s['mediana'] as Doc;
    return DataRow(cells: [
      DataCell(Text(s['setor'] as String), onTap: () => onSector(s['setor'] as String)),
      DataCell(Text('${s['total']}')),
      DataCell(
        Row(mainAxisSize: MainAxisSize.min, children: [
          _logo(api, best['ticker'] as String, 26),
          const SizedBox(width: 6),
          Text(best['ticker'] as String, style: const TextStyle(fontWeight: FontWeight.w600)),
        ]),
        onTap: () => onOpen(best['ticker'] as String),
      ),
      DataCell(Text(number(_nn(best['score']), decimals: 0))),
      DataCell(Tag(best['opiniao'] as String, color: opinionColor(best['opiniao'] as String?))),
      DataCell(Text(_indicator('roe', median['roe']))),
      DataCell(Text(_indicator('margem_liquida', median['margem_liquida']))),
      DataCell(Text(_indicator('pl', median['pl']))),
      DataCell(Text(_indicator('pvp', median['pvp']))),
      DataCell(Text(_indicator('dy', median['dy']))),
    ]);
  }

  @override
  Widget build(BuildContext context) => Section(
    title: 'Panorama dos setores',
    subtitle: 'melhor oportunidade de cada setor e a mediana das empresas dele · toque no setor para ver o top 10',
    child: SingleChildScrollView(
      scrollDirection: Axis.horizontal,
      child: DataTable(
        columnSpacing: 18,
        columns: const [
          DataColumn(label: Text('Setor')),
          DataColumn(label: Text('Empresas'), numeric: true),
          DataColumn(label: Text('Melhor')),
          DataColumn(label: Text('Score'), numeric: true),
          DataColumn(label: Text('2ª opinião')),
          DataColumn(label: Text('ROE med.'), numeric: true),
          DataColumn(label: Text('Mg. líq. med.'), numeric: true),
          DataColumn(label: Text('P/L med.'), numeric: true),
          DataColumn(label: Text('P/VP med.'), numeric: true),
          DataColumn(label: Text('DY med.'), numeric: true),
        ],
        rows: [for (final s in sectors) _row(s)],
      ),
    ),
  );
}

/// The sector's top 10, best opportunity first, with the reasons it loses points.
class _TopList extends StatelessWidget {
  const _TopList({required this.api, required this.sector, required this.onOpen});

  final FinanceApi api;
  final Doc sector;
  final ValueChanged<String> onOpen;

  Widget _tile(BuildContext context, int position, Doc c) {
    final cs = Theme.of(context).colorScheme;
    final failed = [for (final f in (c['reprovado_em'] as List?) ?? const []) '$f'];
    final change = _nn(c['variacao_pct']);
    return ListTile(
      contentPadding: EdgeInsets.zero,
      onTap: () => onOpen(c['ticker'] as String),
      leading: SizedBox(
        width: 48,
        height: 48,
        child: Stack(children: [
          _logo(api, c['ticker'] as String, 44),
          Positioned(
            left: 0,
            top: 0,
            child: CircleAvatar(radius: 9, child: Text('$position', style: const TextStyle(fontSize: 10))),
          ),
        ]),
      ),
      title: Wrap(
        spacing: 8,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          Text(c['ticker'] as String, style: const TextStyle(fontWeight: FontWeight.w600)),
          Tag(c['opiniao'] as String, color: opinionColor(c['opiniao'] as String?)),
          if (c['na_carteira'] == true) const Tag('na carteira', color: Colors.blue),
          Text('score ${number(_nn(c['score']), decimals: 0)} · nota ${number(_nn(c['nota']), decimals: 0)}'),
        ],
      ),
      subtitle: Text(
        '${c['nome']}\n'
        'Preço justo ${currency(_nn(c['preco_justo']))} (${pct(_nn(c['desconto_pct']))} de desconto) · '
        '${c['periodo'] == null ? 'balanço ${c['ano']}' : '12 meses até ${dataBr(c['periodo'] as String?)}'}'
        '${failed.isEmpty ? '' : '\nNão passa em: ${failed.take(3).join('; ')}'}',
      ),
      isThreeLine: true,
      trailing: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        crossAxisAlignment: CrossAxisAlignment.end,
        children: [
          Text(currency(_nn(c['preco']))),
          Text(pct(change), style: TextStyle(color: valueColor(change, cs), fontSize: 12)),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final companies = [for (final c in sector['empresas'] as List) c as Doc];
    return Section(
      title: 'Top ${companies.length} · ${sector['setor']}',
      subtitle: '${sector['total']} empresas com liquidez no setor · toque para abrir a ficha completa',
      child: Column(children: [for (final (i, c) in companies.indexed) _tile(context, i + 1, c)]),
    );
  }
}

/// Top 10 and competitors side by side against the sector median (green: better than the median).
class _Comparison extends StatelessWidget {
  const _Comparison({required this.api, required this.sector, required this.onOpen});

  final FinanceApi api;
  final Doc sector;
  final ValueChanged<String> onOpen;

  Color? _versusMedian(String key, dynamic value, Doc median) {
    final v = _nn(value);
    final m = _nn(median[key]);
    if (v == null || m == null || v == m) return null;
    final higherIsBetter = _compared[key]!.$2;
    final better = higherIsBetter ? v > m : v < m;
    if (key == 'pl' && v < 0) return Colors.red.shade300; // negative P/E: loss, not cheap
    return better ? Colors.green.shade400 : Colors.red.shade300;
  }

  DataRow _row(Doc c, Doc median, {bool top = false}) => DataRow(cells: [
    DataCell(
      Row(mainAxisSize: MainAxisSize.min, children: [
        _logo(api, c['ticker'] as String, 24),
        const SizedBox(width: 6),
        Text(c['ticker'] as String, style: TextStyle(fontWeight: top ? FontWeight.w600 : FontWeight.normal)),
      ]),
      onTap: () => onOpen(c['ticker'] as String),
    ),
    DataCell(Text(number(_nn(c['score']), decimals: 0))),
    DataCell(Text(number(_nn(c['nota']), decimals: 0))),
    DataCell(Text(currency(_nn(c['preco'])))),
    DataCell(Text(_compact(_nn(c['valor_mercado'])))),
    for (final key in _compared.keys)
      DataCell(Text(_indicator(key, c[key]), style: TextStyle(color: _versusMedian(key, c[key], median)))),
  ]);

  DataRow _medianRow(Doc median) => DataRow(
    color: WidgetStatePropertyAll(Colors.blueGrey.withValues(alpha: 0.15)),
    cells: [
      const DataCell(Text('Mediana', style: TextStyle(fontWeight: FontWeight.w600))),
      const DataCell(Text('')),
      const DataCell(Text('')),
      const DataCell(Text('')),
      const DataCell(Text('')),
      for (final key in _compared.keys) DataCell(Text(_indicator(key, median[key]))),
    ],
  );

  @override
  Widget build(BuildContext context) {
    final median = sector['mediana'] as Doc;
    final top = [for (final c in sector['empresas'] as List) c as Doc];
    final others = [for (final c in sector['concorrentes'] as List) c as Doc];
    return Section(
      title: 'Comparativo com as concorrentes',
      subtitle: 'top 10 em negrito, depois as demais do setor · verde: melhor que a mediana; vermelho: pior',
      child: SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        child: DataTable(
          columnSpacing: 16,
          columns: [
            const DataColumn(label: Text('Ativo')),
            const DataColumn(label: Text('Score'), numeric: true),
            const DataColumn(label: Text('Nota'), numeric: true),
            const DataColumn(label: Text('Preço'), numeric: true),
            const DataColumn(label: Text('Valor de mercado'), numeric: true),
            for (final entry in _compared.values) DataColumn(label: Text(entry.$1), numeric: true),
          ],
          rows: [
            _medianRow(median),
            for (final c in top) _row(c, median, top: true),
            for (final c in others) _row(c, median),
          ],
        ),
      ),
    );
  }
}
