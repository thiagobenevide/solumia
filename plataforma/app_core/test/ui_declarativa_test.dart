import 'dart:convert';

import 'package:agent_core/agent_core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

Map<String, dynamic> _tela(String resposta) => {
  'tipo': 'coluna',
  'filhos': [
    {'tipo': 'titulo', 'texto': 'My plugin'},
    {'tipo': 'campo', 'nome': 'name', 'rotulo': 'Name'},
    {
      'tipo': 'botao',
      'rotulo': 'Greet',
      'acao': {
        'metodo': 'GET',
        'caminho': '/ui/greet',
        'enviar': ['name'],
      },
    },
    if (resposta.isNotEmpty) {'tipo': 'texto', 'texto': resposta},
  ],
};

void main() {
  testWidgets('desenha a árvore do plugin e troca a tela pela resposta do botão', (tester) async {
    final pedidos = <Uri>[];
    final cliente = MockClient((request) async {
      pedidos.add(request.url);
      final nome = request.url.queryParameters['name'] ?? '';
      final corpo = request.url.path.endsWith('/greet') ? {'ui': _tela('Olá, $nome!')} : {'ui': _tela('')};
      return http.Response(jsonEncode(corpo), 200, headers: {'content-type': 'application/json'});
    });
    final api = ApiCliente('http://x/', cliente: cliente);
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(body: TelaDeclarativa(api: api, pluginId: 'author.my-plugin')),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('My plugin'), findsOneWidget);
    await tester.enterText(find.byType(TextField), 'Ana');
    await tester.tap(find.text('Greet'));
    await tester.pumpAndSettle();
    expect(find.text('Olá, Ana!'), findsOneWidget);
    expect(pedidos.last.path, '/api/p/author.my-plugin/ui/greet');
  });
}
