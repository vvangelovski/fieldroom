import 'dart:io';

import 'package:renderer_api/renderer_api.dart';

import 'commands.dart';
import 'drafts.dart';
import 'forms.dart';

/// Everything candidate C's screens need, below one folder.
final class DartBackend implements Backend {
  DartBackend({required String folder, required Uri server, required this.buildId})
    : drafts = DriftDrafts(File('$folder/fieldroom/drafts.sqlite3')),
      forms = CachedForms(Directory('$folder/experiment'), server),
      commands = _Outbox(CommandQueue(File('$folder/experiment/commands.sqlite3'), server, const Duration(seconds: 2)));

  @override
  final DraftRepository drafts;
  @override
  final CachedForms forms;
  @override
  final CommandOutbox commands;
  @override
  final String buildId;

  @override
  Future<void> report(String name, Map<String, Object?> data) => forms.report(name, data);
}

/// One command for each job, for a made-up account.
final class _Outbox implements CommandOutbox {
  _Outbox(this._queue);

  final CommandQueue _queue;
  static const _account = 'ana';

  static String _id(String jobId) => 'c-$jobId';

  @override
  Future<String> queue(String jobId, Object? answers) async {
    await _queue.queue({
      'id': _id(jobId),
      'account': _account,
      'workspace': 'main',
      'job': jobId,
      'expected_revision': 1,
      'answers': answers,
    });
    return (await outcome(jobId))!;
  }

  @override
  Future<String?> send(String jobId) async {
    await _queue.drain(_account);
    return outcome(jobId);
  }

  @override
  Future<String?> outcome(String jobId) async =>
      (await _queue.list(_account)).where((queued) => queued.command['id'] == _id(jobId)).firstOrNull?.outcome;
}
