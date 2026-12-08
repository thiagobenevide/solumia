import 'package:agent_core/agent_core.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('a 404 from a route the server does not have asks to update the server', () {
    final erro = ApiErro(404, 'Not Found');
    expect(erro.rotaAusente, isTrue);
    expect(mensagemDeErro(erro), contains('Atualize o servidor'));
  });

  test('a 404 with its own detail is a missing record, not a missing route', () {
    final erro = ApiErro(404, 'Nota não encontrada');
    expect(erro.rotaAusente, isFalse);
    expect(mensagemDeErro(erro), 'Nota não encontrada');
  });
}
