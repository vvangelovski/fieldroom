import 'dart:convert';
import 'dart:io';

import 'package:collection/collection.dart';
import 'package:drift/drift.dart';
import 'package:renderer_api/renderer_api.dart';

import 'database.dart';
import 'http.dart';

/// The offline command experiment, with the rules of ../rust/src/commands.rs: a command is stored
/// before anybody is told that it's queued, is never changed, and is only called accepted because
/// the server said so.
final class CommandQueue {
  CommandQueue(File file, this._server, this._timeout) : _database = _open(file);

  final CommandDatabase _database;
  final Uri _server;
  final Duration _timeout;

  static CommandDatabase _open(File file) {
    makeFolder(file);
    return CommandDatabase(file);
  }

  /// What a server may say. `queued` and `uncertain` are the device's own.
  static const _answers = {'accepted', 'stale', 'revoked', 'id_reused', 'cancelled'};

  /// Stores a command. Once this completes it's queued, whatever happens to the app.
  Future<void> queue(Map<String, Object?> command) => _explained(
    () => _database.transaction(() async {
      final known = await (_database.select(
        _database.commandTable,
      )..where((row) => row.id.equals(command['id']! as String))).getSingleOrNull();
      if (known != null) {
        if (const DeepCollectionEquality().equals(jsonDecode(known.body), command)) return;
        throw const StoreException('id_reused');
      }
      await _database
          .into(_database.commandTable)
          .insert(
            CommandTableCompanion.insert(
              id: command['id']! as String,
              account: command['account']! as String,
              body: jsonEncode(command),
              outcome: 'queued',
            ),
          );
    }),
  );

  /// All commands of an account, the oldest first.
  Future<List<({Map<String, Object?> command, String outcome})>> list(String account) => _explained(() async {
    final rows =
        await (_database.select(_database.commandTable)
              ..where((row) => row.account.equals(account))
              ..orderBy([(row) => OrderingTerm.asc(row.position)]))
            .get();
    return [for (final row in rows) (command: jsonDecode(row.body) as Map<String, Object?>, outcome: row.outcome)];
  });

  /// Sends what this account has queued, in order, and stops at the first that gets no answer.
  Future<void> drain(String account) async {
    for (final (:command, :outcome) in await list(account)) {
      if (outcome != 'queued' && outcome != 'uncertain') continue;
      // Before it's sent: if the app ends now, it must not look as if it never was.
      await _record(command, 'uncertain');
      final answer = await _ask('POST', '/commands', command);
      if (answer == null) break;
      await _record(command, answer);
      // Without access, the account's other commands would only be refused too.
      if (answer == 'revoked') break;
    }
  }

  /// Asks what became of the uncertain ones. A receipt that's missing says nothing: the request
  /// may still be on its way.
  Future<void> reconcile(String account) async {
    for (final (:command, :outcome) in await list(account)) {
      if (outcome != 'uncertain') continue;
      final path = '/receipts/${command['account']}/${command['workspace']}/${command['id']}';
      final answer = await _ask('GET', path);
      if (answer != null) await _record(command, answer);
    }
  }

  /// Gives up a command. If it was sent, only the server can promise that it won't happen.
  Future<void> cancel(String account, String id) async {
    for (final (:command, :outcome) in await list(account)) {
      if (command['id'] != id) continue;
      final answer = switch (outcome) {
        'queued' => 'cancelled',
        'uncertain' => await _ask('POST', '/cancellations', command),
        _ => null,
      };
      if (answer != null) await _record(command, answer);
    }
  }

  Future<void> close() => _database.close();

  /// `null` means that nothing is known: no answer, or one this app doesn't understand.
  Future<String?> _ask(String method, String path, [Object? body]) async {
    try {
      final answer = await ask(_server, method, path, body: body, limit: 1024, timeout: _timeout);
      return switch (jsonDecode(utf8.decode(answer.body))) {
        {'outcome': final String outcome} when _answers.contains(outcome) => outcome,
        _ => null,
      };
    } on Exception {
      return null;
    }
  }

  Future<void> _record(Map<String, Object?> command, String outcome) => _explained(
    () => _database.transaction(
      () => (_database.update(_database.commandTable)..where((row) => row.id.equals(command['id']! as String))).write(
        CommandTableCompanion(outcome: Value(outcome)),
      ),
    ),
  );

  Future<T> _explained<T>(Future<T> Function() work) async {
    try {
      return await work();
    } on Object catch (error) {
      throw explain(error, refused: _database.refused);
    }
  }
}
