import 'dart:io';
import 'dart:ui' as ui;

import 'package:agent_arquivos/src/files_api.dart';
import 'package:agent_arquivos/src/models.dart';
import 'package:agent_arquivos/src/screens/shelf_detail.dart';
import 'package:agent_arquivos/src/screens/shelf_tab.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

/// Shelf data without the network.
class _FakeApi extends FilesApi {
  _FakeApi(this.items) : super('http://localhost:1');

  final List<LiteratureItem> items;

  @override
  Future<(List<LiteratureItem>, ShelfOrganizing)> literature() async =>
      (items, ShelfOrganizing('parado', 0, 0, null));

  @override
  Uri thumbnailOf(String id) => Uri.parse('http://localhost:1/x.png');
}

LiteratureItem _item(String id, String title, WorkKind? kind, {String area = 'Tecnologia', String subtype = ''}) =>
    LiteratureItem.fromJson({
      'id': id,
      'origem': 'arquivo',
      'arquivo_id': id,
      'titulo': title,
      'material': kind?.key,
      'subtipo': subtype,
      'autores': 'Kleppmann, M.; Silva, A.',
      'ano': '2017',
      'area': area,
      'resumo': 'Como sistemas de dados escalam, falham e se recuperam.',
      'status': 'pronto',
    });

final _items = [
  _item('a1', 'Designing Data-Intensive Applications', WorkKind.book),
  _item('a2', 'Attention Is All You Need', WorkKind.article, subtype: 'anais de congresso'),
  _item('a3', 'Metastable Failures in the Wild', WorkKind.article, area: 'Engenharia'),
  _item('a4', 'Psicologia Financeira', WorkKind.book, area: 'Finanças'),
  _item('a5', 'Relatório de despesas 2024', WorkKind.other, area: 'Finanças'),
  _item('a6', 'Tese: Previsão de inadimplência', WorkKind.other, subtype: 'tese', area: 'Finanças'),
  _item('a7', 'Sem classificação ainda', null),
  _item('a8', 'Clean Architecture', WorkKind.book),
];

Future<void> _fonts() async {
  final dir = '${Platform.environment['HOME']}/development/flutter/bin/cache/artifacts/material_fonts';
  final roboto = FontLoader('Roboto')..addFont(File('$dir/Roboto-Regular.ttf').readAsBytes().then(ByteData.sublistView));
  final bold = FontLoader('Roboto')..addFont(File('$dir/Roboto-Bold.ttf').readAsBytes().then(ByteData.sublistView));
  final icons = FontLoader('MaterialIcons')
    ..addFont(File('$dir/MaterialIcons-Regular.otf').readAsBytes().then(ByteData.sublistView));
  await roboto.load();
  await bold.load();
  await icons.load();
}

void main() {
  testWidgets('estante: capas, filtros e painel do escolhido', (tester) async {
    await tester.runAsync(_fonts);
    tester.view.physicalSize = const Size(1600, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final key = GlobalKey();
    await tester.pumpWidget(
      MaterialApp(
        theme: ThemeData(brightness: Brightness.dark, fontFamily: 'Roboto'),
        home: Scaffold(body: RepaintBoundary(key: key, child: ShelfTab(api: _FakeApi(_items)))),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Biblioteca principal'), findsOneWidget);
    expect(find.text('Teses e dissertações'), findsOneWidget);

    await tester.tap(find.text('Designing Data-Intensive Applications').first);
    await tester.pumpAndSettle();
    expect(find.text('Ler agora (PDF)'), findsOneWidget);
    expect(find.text('Como sistemas de dados escalam, falham e se recuperam.'), findsOneWidget);

    final out = Platform.environment['SHELF_PNG'];
    if (out != null) {
      final boundary = key.currentContext!.findRenderObject()! as RenderRepaintBoundary;
      await tester.runAsync(() async {
        final image = await boundary.toImage();
        final png = await image.toByteData(format: ui.ImageByteFormat.png);
        await File(out).writeAsBytes(png!.buffer.asUint8List());
      });
    }
  });

  test('citação ABNT', () {
    expect(citationOf(_items[0]), 'KLEPPMANN, M.; SILVA, A.. Designing Data-Intensive Applications. 2017.');
  });
}
