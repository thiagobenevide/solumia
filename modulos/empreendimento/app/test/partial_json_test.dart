import 'package:agent_empreendimento/src/ui/partial_json.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('closes an open string and brackets', () {
    final value = parsePartialJson('{"title": "Astro na Lu') as Map;
    expect(value['title'], 'Astro na Lu');
  });

  test('drops a key that has no value yet', () {
    final value = parsePartialJson('{"title": "X", "objects": [{"id": "astro"}, {"kind":') as Map;
    expect(value['title'], 'X');
    expect((value['objects'] as List).first, {'id': 'astro'});
  });

  test('drops a number cut in half and a trailing comma', () {
    final value = parsePartialJson('{"color": [0.8, 0.') as Map;
    expect(value['color'], [0.8]);
    expect(parsePartialJson('{"a": 1,'), {'a': 1});
  });

  test('null while nothing is readable', () {
    expect(parsePartialJson('Thinking...'), isNull);
  });
}
