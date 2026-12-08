import 'dart:io';
import 'dart:ui' as ui;

import 'package:agent_arquivos/src/models.dart';
import 'package:agent_arquivos/src/screens/shelf_opening.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

LiteratureItem _item(WorkKind kind, String title) => LiteratureItem.fromJson({
  'id': 'x',
  'origem': 'arquivo',
  'arquivo_id': 'x',
  'titulo': title,
  'material': kind.key,
  'subtipo': kind == WorkKind.article ? 'anais de congresso' : 'livro técnico',
  'autores': 'Vaswani, A.; Shazeer, N.',
  'ano': 2017,
  'area': 'Inteligência artificial',
  'status': 'pronto',
});

Future<void> _fonts() async {
  final dir = '${Platform.environment['HOME']}/development/flutter/bin/cache/artifacts/material_fonts';
  for (final f in ['Roboto-Regular.ttf', 'Roboto-Bold.ttf']) {
    final loader = FontLoader('Roboto')..addFont(File('$dir/$f').readAsBytes().then(ByteData.sublistView));
    await loader.load();
  }
}

Future<void> _frame(WidgetTester tester, LiteratureItem item, double at, String? out) async {
  final key = GlobalKey();
  await tester.pumpWidget(
    MaterialApp(
      theme: ThemeData(fontFamily: 'Roboto'),
      home: RepaintBoundary(
        key: key,
        child: ColoredBox(
          color: const Color(0xFF0E0F13),
          child: ShelfOpening(
            key: ValueKey('${item.title}$at'),
            item: item,
            from: const Rect.fromLTWH(140, 520, 128, 180),
            color: const Color(0xFF1F4E8C),
            thumbnail: null,
            headers: const {},
            at: at,
          ),
        ),
      ),
    ),
  );
  await tester.pump();
  expect(tester.takeException(), isNull);
  if (out == null) return;
  final boundary = key.currentContext!.findRenderObject()! as RenderRepaintBoundary;
  await tester.runAsync(() async {
    final image = await boundary.toImage(pixelRatio: 0.5);
    final png = await image.toByteData(format: ui.ImageByteFormat.png);
    await File('$out/${item.material!.key}_${(at * 100).round()}.png').writeAsBytes(png!.buffer.asUint8List());
  });
}

void main() {
  testWidgets('abertura de livro e de artigo quadro a quadro', (tester) async {
    await tester.runAsync(_fonts);
    tester.view.physicalSize = const Size(1400, 860);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final out = Platform.environment['SHELF_FRAMES'];
    final book = _item(WorkKind.book, 'Designing Data-Intensive Applications');
    final article = _item(WorkKind.article, 'Attention Is All You Need');
    for (final at in [0.2, 0.5, 0.68, 0.8, 0.94]) {
      await _frame(tester, book, at, out);
    }
    for (final at in [0.2, 0.5, 0.7, 0.82, 0.94]) {
      await _frame(tester, article, at, out);
    }
  });

  testWidgets('o leitor abre por baixo da cena e a cena some depois, sem voltar para a estante', (tester) async {
    tester.view.physicalSize = const Size(1400, 860);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final book = _item(WorkKind.book, 'Livro');
    await tester.pumpWidget(
      MaterialApp(
        home: Builder(
          builder: (context) => Scaffold(
            body: Center(
              child: TextButton(
                onPressed: () => playOpening(
                  context,
                  item: book,
                  from: const Rect.fromLTWH(140, 520, 128, 180),
                  color: Colors.blue,
                  thumbnail: null,
                  headers: const {},
                  onOpen: () => Navigator.of(context).push(
                    MaterialPageRoute<void>(builder: (_) => const Scaffold(body: Text('LEITOR'))),
                  ),
                ),
                child: const Text('ESTANTE'),
              ),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('ESTANTE'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 1000));
    expect(find.text('LEITOR'), findsNothing); // still opening the book
    await tester.pump(const Duration(milliseconds: 1000));
    await tester.pump(const Duration(milliseconds: 400));
    expect(find.text('LEITOR'), findsOneWidget); // opened under the scene
    await tester.pump(const Duration(milliseconds: 500)); // scene ends
    await tester.pump(const Duration(milliseconds: 500)); // reader builds
    await tester.pumpAndSettle(); // dissolve
    expect(find.byType(ShelfOpening), findsNothing); // the scene is gone
    expect(find.text('LEITOR'), findsOneWidget); // and the reader stayed
  });
}
