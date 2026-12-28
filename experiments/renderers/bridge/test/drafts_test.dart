// The contract, with the real fieldroom-core and the real generated bindings.
import 'dart:convert';
import 'dart:io';

import 'package:renderer_api/contract.dart';
import 'package:renderer_api/renderer_api.dart';
import 'package:renderer_bridge/renderer_bridge.dart';
import 'package:test/test.dart';

void main() {
  late Directory folder;
  setUpAll(() => loadRust(_built()));
  setUp(() => folder = Directory.systemTemp.createTempSync('drafts'));
  tearDown(() => folder.deleteSync(recursive: true));

  final fixture = jsonDecode(File('../fixtures/drafts.json').readAsStringSync()) as Map<String, Object?>;
  draftContract(
    open: (path) async => RustDrafts(path),
    folder: () => folder.path,
    roundTrips: fixture['round_trips']! as List<Object?>,
  );

  test('the errors of the core arrive as they are', () async {
    File('${folder.path}/a-file').writeAsStringSync('');
    final store = RustDrafts('${folder.path}/a-file/drafts.sqlite3');
    expect(await failure(store.save('17', 1)), StoreErrorKind.open);
    expect(await failure(store.watch('17').first), StoreErrorKind.open);
    await store.close();
  });

  test('half a character is refused, not stored as something else', () async {
    final store = RustDrafts('${folder.path}/drafts.sqlite3');
    expect(await failure(store.save('17', 'half \ud83d')), StoreErrorKind.database);
    expect(await store.watch('17').first, isNull);
    await store.close();
  });

  test('the store that candidate C is tested with opens here too', () async {
    final copy = File('../fixtures/rust-drafts.sqlite3').copySync('${folder.path}/drafts.sqlite3');
    final store = RustDrafts(copy.path);
    expect((await store.watch('demo-17').first)?.version, 2);
    await store.close();
  });
}

/// What the build hook compiled for this run: the newest, if there are several.
String _built() {
  final builds = Directory('.dart_tool/hooks_runner/shared/renderer_bridge/build')
      .listSync(recursive: true)
      .whereType<File>()
      .where((file) => RegExp(r'/release/librenderer_bridge\.(so|dylib)$').hasMatch(file.path))
      .toList();
  builds.sort((a, b) => a.lastModifiedSync().compareTo(b.lastModifiedSync()));
  return builds.last.absolute.path;
}
