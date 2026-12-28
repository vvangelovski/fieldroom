import 'dart:convert';
import 'dart:io';

import 'package:renderer_api/contract.dart';
import 'package:renderer_api/renderer_api.dart';
import 'package:renderer_dart_core/renderer_dart_core.dart';
import 'package:sqlite3/sqlite3.dart';
import 'package:test/test.dart';

void main() {
  late Directory folder;
  setUp(() => folder = Directory.systemTemp.createTempSync('drafts'));
  tearDown(() => folder.deleteSync(recursive: true));

  final fixture = jsonDecode(File('../fixtures/drafts.json').readAsStringSync()) as Map<String, Object?>;
  draftContract(
    open: (path) async => DriftDrafts(File(path)),
    folder: () => folder.path,
    roundTrips: fixture['round_trips']! as List<Object?>,
  );

  test('the store has the settings and the schema of fieldroom-core', () async {
    final file = File('${folder.path}/drafts.sqlite3');
    final store = DriftDrafts(file);
    await store.save('17', 1);
    final database = sqlite3.open(file.path);
    expect(database.select('PRAGMA journal_mode').single.values, ['wal']);
    expect(database.select('PRAGMA user_version').single.values, [1]);
    final columns = database.select('PRAGMA table_info(draft)');
    expect(
      [for (final column in columns) '${column['name']} ${column['type']} ${column['notnull']} ${column['pk']}'],
      ['job_id TEXT 1 1', 'answers TEXT 1 0', 'version INTEGER 1 0'],
    );
    database.close();
    await store.close();
  });

  test('a store that Rust wrote opens as it is, from a copy', () async {
    // Written by fieldroom-core at 301461d: see fixtures/README.md.
    final copy = File('../fixtures/rust-drafts.sqlite3').copySync('${folder.path}/drafts.sqlite3');
    final store = DriftDrafts(copy);
    final draft = await store.watch('demo-17').first;
    expect(draft?.answers, {'result': 'repair', 'notes': 'Каиш 皮带 👩‍🔧'});
    expect(draft?.version, 2);
    expect((await store.save('demo-17', 'more')).version, 3);
    await store.close();
  });

  test('a store of a newer app is left alone', () async {
    final file = File('${folder.path}/drafts.sqlite3');
    final store = DriftDrafts(file);
    await store.save('17', 'kept');
    await store.close();
    void version(int to) => sqlite3.open(file.path)
      ..execute('PRAGMA user_version = $to')
      ..close();
    version(99);
    final older = DriftDrafts(file);
    expect(await failure(older.save('17', 'lost')), StoreErrorKind.tooNew);
    expect(await failure(older.save('17', 'lost')), StoreErrorKind.tooNew);
    expect(await failure(older.watch('17').first), StoreErrorKind.tooNew);
    await older.close();
    version(1);
    final again = DriftDrafts(file);
    expect((await again.watch('17').first)?.answers, 'kept');
    await again.close();
  });

  test('a store that cannot be opened answers with the reason', () async {
    File('${folder.path}/a-file').writeAsStringSync('');
    final store = DriftDrafts(File('${folder.path}/a-file/drafts.sqlite3'));
    expect(await failure(store.save('17', 1)), StoreErrorKind.open);
    expect(await failure(store.watch('17').first), StoreErrorKind.open);
  });

  test("a locked store says so without what was typed, and the next save works", () async {
    final file = File('${folder.path}/drafts.sqlite3');
    final store = DriftDrafts(file);
    await store.save('17', 'before');
    final other = sqlite3.open(file.path)..execute('BEGIN IMMEDIATE');
    await expectLater(
      store.save('17', 'secret'),
      throwsA(isA<StoreException>().having((e) => e.message, 'message', isNot(contains('secret')))),
    );
    other
      ..execute('ROLLBACK')
      ..close();
    expect((await store.save('17', 'after')).version, 2);
    await store.close();
  });

  test('killing the app loses nothing it called saved', () async {
    final path = '${folder.path}/drafts.sqlite3';
    var last = 0;
    for (final waitFor in [1, 7, 40]) {
      final app = await Process.start(Platform.resolvedExecutable, ['run', 'test/save_until_killed.dart', path]);
      final said = <int>[];
      await for (final line in app.stdout.transform(utf8.decoder).transform(const LineSplitter())) {
        if (!line.startsWith('saved ')) continue;
        said.add(int.parse(line.substring(6)));
        if (said.length == waitFor) app.kill(ProcessSignal.sigkill);
      }
      last = said.last;
      final store = DriftDrafts(File(path));
      expect((await store.watch('17').first)?.answers, anyOf(last, last + 1));
      await store.close();
    }
    expect(last, greaterThanOrEqualTo(40));
  }, timeout: const Timeout(Duration(minutes: 3)));
}
