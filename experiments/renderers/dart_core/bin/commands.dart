// The queue as a command line, for tests/offline.py. See ../rust/src/bin/commands.rs.
import 'dart:convert';
import 'dart:io';

import 'package:renderer_api/renderer_api.dart';
import 'package:renderer_dart_core/renderer_dart_core.dart';

Future<void> main(List<String> arguments) async {
  final [database, server, account, what, ...rest] = arguments;
  final queue = CommandQueue(File(database), Uri.parse('http://$server'), const Duration(seconds: 1));
  Map<String, Object?> command() => jsonDecode(rest.first) as Map<String, Object?>;
  String? error;
  try {
    await switch (what) {
      'queue' => queue.queue(command()),
      'drain' => queue.drain(account),
      'reconcile' => queue.reconcile(account),
      'cancel' => queue.cancel(account, command()['id']! as String),
      _ => Future<void>.value(),
    };
  } on StoreException catch (failure) {
    error = failure.message;
  }
  final commands = [
    for (final (:command, :outcome) in await queue.list(account)) {'command': command, 'outcome': outcome},
  ];
  stdout.writeln(jsonEncode({'error': error, 'commands': commands}));
  await queue.close();
}
