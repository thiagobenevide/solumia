import 'package:agent/modulos.dart';
import 'package:agent/shell.dart';
import 'package:agent_core/agent_core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class _Simples extends Modulo {
  const _Simples(this.id, this.nome);
  @override
  final String id;
  @override
  final String nome;
  @override
  String get descricao => '';
  @override
  IconData get icone => Icons.circle_outlined;
  @override
  Widget construir(BuildContext context) => Text('tela de $nome');
}

void main() {
  testWidgets('a switched-off module stays in the menu and explains itself without opening a tab', (t) async {
    t.view.physicalSize = const Size(1600, 900);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.reset);
    final modulos = <Modulo>[
      const ModuloDesligado(_Simples('a', 'Saúde'), MotivoDesligado.desligado),
      const _Simples('b', 'Notas'),
    ];
    await t.pumpWidget(MaterialApp(home: Shell(modulos: modulos, aoSair: () {}, api: ApiCliente('http://localhost'))));
    await t.pump(const Duration(seconds: 1));
    // the first usable module opens, not the switched-off one
    expect(find.text('tela de Notas'), findsOneWidget);
    await t.tap(find.text('Saúde').hitTestable().first);
    await t.pump(const Duration(milliseconds: 300));
    expect(find.text('Saúde está desligado'), findsOneWidget);
    expect(find.text('tela de Saúde'), findsNothing);
    await t.tap(find.text('Fechar'));
    await t.pump(const Duration(milliseconds: 300));
    expect(find.text('tela de Notas'), findsOneWidget);
  });
}
