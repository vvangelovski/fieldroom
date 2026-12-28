// The shared fixtures, which the Rust loader is tested with too.
import 'dart:convert';
import 'dart:io';

import 'package:renderer_api/renderer_api.dart';
import 'package:renderer_dart_core/renderer_dart_core.dart';
import 'package:test/test.dart';

List<int> fixture(String name) {
  if (name == 'E-oversized') {
    final json = jsonDecode(utf8.decode(fixture('B'))) as Map<String, Object?>;
    return utf8.encode(jsonEncode({...json, 'title': 'x' * 70000}));
  }
  return File('../fixtures/$name.json').readAsBytesSync();
}

Object codeOf(List<int> bytes) {
  try {
    final (:form, json: _) = parseDefinition(bytes);
    return [
      for (final field in form.fields)
        if (!field.isSupported) field.key,
    ];
  } on DefinitionException catch (error) {
    return error.code;
  }
}

void main() {
  final agreed = jsonDecode(utf8.decode(fixture('definitions'))) as Map<String, Object?>;
  test('every fixture is taken or refused as agreed', () {
    for (final MapEntry(key: name, :value) in (agreed['fixtures']! as Map<String, Object?>).entries) {
      final expected = value! as Map<String, Object?>;
      expect(codeOf(fixture(name)), expected['ok'] == true ? expected['unsupported'] : expected['error'], reason: name);
    }
    for (final one in (agreed['invalid']! as List<Object?>).cast<Map<String, Object?>>()) {
      final json = jsonDecode(utf8.decode(fixture('A'))) as Map<String, Object?>;
      final changed = {...json, ...one['change']! as Map<String, Object?>};
      expect(codeOf(utf8.encode(jsonEncode(changed))), one['error'], reason: '${one['why']}');
    }
  });

  test('an unreachable server changes nothing', () async {
    final folder = Directory.systemTemp.createTempSync('forms');
    addTearDown(() => folder.deleteSync(recursive: true));
    // Port 1 is reserved, and nothing listens there.
    final forms = CachedForms(Directory('${folder.path}/forms'), Uri.parse('http://127.0.0.1:1'));
    await expectLater(forms.refresh(), throwsA(isA<StoreException>()));
    expect(await forms.cached(), isNull);
  });
}
