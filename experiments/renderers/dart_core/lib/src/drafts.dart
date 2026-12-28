import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:drift/drift.dart';
import 'package:renderer_api/renderer_api.dart';

import 'database.dart';

/// Drafts in SQLite, with what fieldroom-core's `DraftStore` promises.
final class DriftDrafts implements DraftRepository {
  /// Opens the database when it's first needed. If that fails, everything asked of it says why.
  DriftDrafts(File file) : _file = file;

  final File _file;
  int _observers = 0;
  bool _closed = false;

  /// What was asked for so far. Drift would run two transactions in the order in which they reach
  /// its lock, and nothing promises that it's the order of the calls.
  Future<void> _last = Future.value();

  late final DraftDatabase _database = () {
    makeFolder(_file);
    return DraftDatabase(_file);
  }();

  @override
  Future<Draft> save(String jobId, Object? answers) {
    if (_closed) return Future.error(_isClosed);
    // Now, so nothing the caller changes later gets into this save.
    final text = jsonEncode(answers);
    return _inOrder(() async {
      final row = await _database.transaction(
        () => _database
            .into(_database.draftTable)
            .insertReturning(
              DraftTableCompanion.insert(jobId: jobId, answers: text, version: 1),
              onConflict: DoUpdate(
                (old) => DraftTableCompanion.custom(answers: Constant(text), version: old.version + const Constant(1)),
              ),
            ),
      );
      return _draft(row);
    });
  }

  @override
  Stream<Draft?> watch(String jobId) {
    StreamSubscription<DraftTableData?>? rows;
    var wanted = true;
    late final StreamController<Draft?> updates;

    void hear() {
      final query = _database.select(_database.draftTable)..where((draft) => draft.jobId.equals(jobId));
      // Drift runs the query again after each commit to the table, whichever job it was for.
      rows = query.watchSingleOrNull().distinct().listen(
        (row) {
          try {
            updates.add(row == null ? null : _draft(row));
          } on FormatException {
            updates.addError(StoreException('the draft of $jobId is damaged'));
          }
        },
        onError: (Object error) => updates.addError(explain(error, refused: _database.refused)),
        onDone: updates.close,
      );
    }

    updates = StreamController(
      onListen: () {
        if (_closed) {
          updates.addError(_isClosed);
          return;
        }
        _observers++;
        // After the saves that were asked for before, so the first update has them.
        unawaited(
          _inOrder(() async {
            if (wanted) hear();
          }).catchError((Object error) => updates.addError(error)),
        );
      },
      onCancel: () async {
        if (!wanted) return;
        wanted = false;
        if (!_closed) _observers--;
        await rows?.cancel();
      },
    );
    return updates.stream;
  }

  @override
  Future<int> observerCount() async => _observers;

  @override
  Future<void> close() async {
    if (_closed) return _last;
    _closed = true;
    _observers = 0;
    // The error of a store that never opened was told to whoever asked something of it.
    return _last = _last.then((_) => _database.close()).catchError((Object _) {});
  }

  Future<T> _inOrder<T>(Future<T> Function() work) {
    final done = _last.then((_) => work()).catchError((Object error) => throw explain(error, refused: _refused));
    // The next one runs whether this worked or not.
    _last = done.then((_) {}, onError: (_) {});
    return done;
  }

  StoreException? get _refused {
    try {
      return _database.refused;
    } on StoreException {
      return null; // There's no database: its folder can't be made, which is the error already.
    }
  }

  static const _isClosed = StoreException('the store is closed', kind: StoreErrorKind.closed);

  static Draft _draft(DraftTableData row) =>
      Draft(jobId: row.jobId, answers: jsonDecode(row.answers), version: row.version);
}
