/// What every [DraftRepository] has to do. Each backend's tests run it against its real store.
library;

import 'dart:async';

import 'package:test_api/scaffolding.dart';
import 'package:test_api/test_api.dart' show TestFailure;

import 'renderer_api.dart';

/// Opens a store on this file.
typedef OpenStore = Future<DraftRepository> Function(String path);

/// `folder` gives each test an empty folder. `roundTrips` are the answers of fixtures/drafts.json.
void draftContract({
  required OpenStore open,
  required String Function() folder,
  required List<Object?> roundTrips,
}) {
  test('answers come back as they were, from a store opened again', () async {
    final path = '${folder()}/made/on/demand/drafts.sqlite3';
    for (final (index, answers) in roundTrips.indexed) {
      final store = await open(path);
      final saved = await store.save('17', answers);
      same(saved.version, index + 1);
      await store.close();
      final again = await open(path);
      final draft = await again.watch('17').first;
      same(draft?.answers, answers);
      same(draft?.version, index + 1);
      await again.close();
    }
  });

  test('the last of many quick saves stays, without waiting for any', () async {
    final store = await open('${folder()}/drafts.sqlite3');
    final saves = [for (var typed = 1; typed <= 200; typed++) store.save('17', typed)];
    final versions = [for (final save in saves) (await save).version];
    same(versions, [for (var version = 1; version <= 200; version++) version]);
    same((await store.watch('17').first)?.answers, 200);
    await store.close();
  });

  test('an observer hears the draft now, each change after it, and no other job', () async {
    final store = await open('${folder()}/drafts.sqlite3');
    final heard = StreamIterator(store.watch('17'));
    same(await heard.moveNext(), true);
    same(heard.current, null);
    await store.save('18', 'another job');
    for (final answers in ['one', 'two', 'three']) {
      await store.save('17', answers);
      same(await heard.moveNext(), true);
      same(heard.current?.answers, answers);
    }
    await heard.cancel();
    await store.close();
  });

  test('nothing is lost between the first update and the next', () async {
    final store = await open('${folder()}/drafts.sqlite3');
    for (var round = 0; round < 50; round++) {
      final last = Completer<void>();
      final observer = store.watch('17').listen((draft) {
        if (draft?.answers == round) last.complete();
      });
      final saving = store.save('17', round);
      await last.future.timeout(const Duration(seconds: 10));
      await saving;
      await observer.cancel();
    }
    await store.close();
  });

  test('a cancelled observer is let go of, and hears nothing more', () async {
    final store = await open('${folder()}/drafts.sqlite3');
    await count(store, 0);
    var heard = 0;
    for (var round = 0; round < 20; round++) {
      final first = Completer<void>();
      final observer = store.watch('17').listen((_) {
        heard++;
        if (!first.isCompleted) first.complete();
      });
      await first.future;
      await count(store, 1);
      await observer.cancel();
      await count(store, 0);
    }
    final before = heard;
    await store.save('17', 'unheard');
    same(heard, before);
    await store.close();
  });

  test('cancelling during a save keeps the save', () async {
    final store = await open('${folder()}/drafts.sqlite3');
    final observer = store.watch('17').listen((_) {});
    final saving = store.save('17', 'kept');
    await observer.cancel();
    same((await saving).answers, 'kept');
    await count(store, 0);
    await store.close();
  });

  test('closing finishes the saves first, and says so afterwards', () async {
    final path = '${folder()}/drafts.sqlite3';
    final store = await open(path);
    final saves = [for (var typed = 1; typed <= 20; typed++) store.save('17', typed)];
    await store.close();
    same((await Future.wait(saves)).last.answers, 20);
    await store.close();
    same(await failure(store.save('17', 'late')), StoreErrorKind.closed);
    same(await failure(store.watch('17').first), StoreErrorKind.closed);
    final again = await open(path);
    same((await again.watch('17').first)?.answers, 20);
    await again.close();
  });
}

/// What went wrong with something that must fail.
Future<StoreErrorKind?> failure(Future<Object?> something) async {
  try {
    await something;
    return null;
  } on StoreException catch (error) {
    return error.kind;
  }
}

/// Waits until the store holds this many observers: letting go is asked for, not awaited.
Future<void> count(DraftRepository store, int wanted) async {
  final waited = Stopwatch()..start();
  while (await store.observerCount() != wanted) {
    if (waited.elapsed > const Duration(seconds: 5)) {
      throw TestFailure('${await store.observerCount()} observers, not $wanted');
    }
    await Future<void>.delayed(const Duration(milliseconds: 1));
  }
}

/// Deep equality of JSON values. Not by a matcher, so that this library needs no test runner.
void same(Object? found, Object? wanted) {
  if (!_equal(found, wanted)) throw TestFailure('found $found, not $wanted');
}

bool _equal(Object? a, Object? b) => switch ((a, b)) {
  (final Map<Object?, Object?> a, final Map<Object?, Object?> b) =>
    a.length == b.length && a.keys.every((key) => b.containsKey(key) && _equal(a[key], b[key])),
  (final List<Object?> a, final List<Object?> b) =>
    a.length == b.length && Iterable<int>.generate(a.length).every((i) => _equal(a[i], b[i])),
  _ => a == b,
};
