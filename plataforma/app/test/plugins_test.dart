import 'package:agent/plugins.g.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('plugins do app: ids únicos e a ordem da navegação de antes', () {
    final ordenados = [...pluginsApp]..sort((a, b) => a.ordem.compareTo(b.ordem));
    final ids = <String>[];
    for (final plugin in ordenados) {
      ids.add(plugin.id);
    }
    expect(ids.toSet().length, ids.length);
    expect(ids, [
      'solumia.painel',
      'solumia.empreendimento',
      'solumia.notas',
      'solumia.arquivos',
      'solumia.saude',
      'solumia.estudos',
      'solumia.rotinas',
      'solumia.financas',
      'solumia.design',
      'solumia.eletronica',
      'solumia.codigo',
    ]);
  });
}
