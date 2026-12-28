import 'dart:io';

import 'package:drift/drift.dart';
import 'package:drift/isolate.dart' show DriftRemoteException;
import 'package:drift/native.dart';
import 'package:renderer_api/renderer_api.dart';
import 'package:sqlite3/common.dart' show CommonDatabase;

part 'database.g.dart';

/// The same table as in fieldroom-core's schema.rs, to the letter, so a store that Rust wrote can
/// be opened here.
class DraftTable extends Table {
  @override
  String get tableName => 'draft';
  TextColumn get jobId => text()();
  TextColumn get answers => text()();
  IntColumn get version => integer()();
  @override
  Set<Column<Object>> get primaryKey => {jobId};
  @override
  bool get isStrict => true;
}

/// The offline command experiment's table, as in ../rust/src/commands.rs.
class CommandTable extends Table {
  @override
  String get tableName => 'command';
  IntColumn get position => integer().nullable()();
  TextColumn get id => text().unique()();
  TextColumn get account => text()();
  TextColumn get body => text()();
  TextColumn get outcome => text()();
  @override
  Set<Column<Object>> get primaryKey => {position};
  @override
  bool get isStrict => true;
}

@DriftDatabase(tables: [DraftTable])
class DraftDatabase extends _$DraftDatabase with _Versioned {
  DraftDatabase(File file) : super(_open(file));
}

@DriftDatabase(tables: [CommandTable])
class CommandDatabase extends _$CommandDatabase with _Versioned {
  CommandDatabase(File file) : super(_open(file));
}

/// Refuses a store that a newer app wrote. Drift calls `onUpgrade` for a downgrade too, and by
/// default only complains about it in debug builds.
mixin _Versioned on GeneratedDatabase {
  /// Why it can't be opened, if that's because of its version. What Drift throws came through
  /// another isolate as a text.
  StoreException? refused;

  @override
  int get schemaVersion => 1;

  @override
  MigrationStrategy get migration => MigrationStrategy(
    onUpgrade: (migrator, from, to) async => throw refused = StoreException(
      'a newer app wrote this store (schema $from, this app knows $to)',
      kind: StoreErrorKind.tooNew,
    ),
  );
}

/// SQLite works on an isolate of its own, so a commit never holds up a frame.
QueryExecutor _open(File file) => NativeDatabase.createInBackground(file, setup: _setUp);

/// The settings of fieldroom-core, for the reasons that schema.rs gives. A top-level function,
/// because it's sent to the isolate.
void _setUp(CommonDatabase database) => database
  ..execute('PRAGMA busy_timeout = 5000')
  ..execute('PRAGMA journal_mode = WAL')
  ..execute('PRAGMA synchronous = FULL')
  ..execute('PRAGMA fullfsync = ON');

/// Makes the folder that the file goes into.
void makeFolder(File file) {
  try {
    file.parent.createSync(recursive: true);
  } on FileSystemException catch (error) {
    throw StoreException(
      "the store can't be opened: ${file.parent.path}: ${error.osError?.message ?? error.message}",
      kind: StoreErrorKind.open,
    );
  }
}

/// What went wrong, without the statement and its parameters. SqliteException would print both,
/// and the parameters are what somebody typed.
StoreException explain(Object error, {StoreException? refused}) {
  final cause = error is DriftRemoteException ? error.remoteCause : error;
  return switch (cause) {
    _ when refused != null => refused,
    final StoreException known => known,
    final SqliteException sqlite => StoreException(
      'the store failed: ${sqlite.message} (${sqlite.extendedResultCode})',
    ),
    _ => StoreException('the store failed: ${cause.runtimeType}'),
  };
}
