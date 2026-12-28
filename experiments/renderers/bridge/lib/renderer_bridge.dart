/// Candidate B's backend: fieldroom-core, through the generated bindings in src/rust.
library;

import 'dart:async';
import 'dart:convert';

import 'package:flutter_rust_bridge/flutter_rust_bridge_for_generated_io.dart' show ExternalLibrary;
import 'package:renderer_api/renderer_api.dart';

import 'src/rust/api.dart';
import 'src/rust/frb_generated.dart';

/// Loads the Rust library. Once in each isolate, before anything else here. A packaged app finds
/// its library by name. Under `dart test` flutter_rust_bridge 2.13 doesn't, so tests give the file.
Future<void> loadRust([String? library]) =>
    RustLib.init(externalLibrary: library == null ? null : ExternalLibrary.open(library));

/// Everything candidate B's screens need, below one folder.
final class RustBackend implements Backend {
  RustBackend._(this.drafts, BridgeExperiment experiment, this.buildId)
    : _experiment = experiment,
      forms = _Forms(experiment),
      commands = _Outbox(experiment);

  static Future<RustBackend> open({required String folder, required String buildId}) async => RustBackend._(
    RustDrafts('$folder/fieldroom/drafts.sqlite3'),
    await BridgeExperiment.open(folder: '$folder/experiment'),
    buildId,
  );

  final BridgeExperiment _experiment;
  @override
  final DraftRepository drafts;
  @override
  final FormSource forms;
  @override
  final CommandOutbox commands;
  @override
  final String buildId;

  @override
  Future<void> report(String name, Map<String, Object?> data) =>
      _said(_experiment.report(name: name, data: jsonEncode(data)));
}

/// Drafts in fieldroom-core's `DraftStore`.
final class RustDrafts implements DraftRepository {
  RustDrafts(String path) : _store = BridgeStore.open(path: path);

  final BridgeStore _store;

  @override
  Future<Draft> save(String jobId, Object? answers) {
    // Not in an async function's later part: the call below puts the save in the store's queue.
    final PendingSave pending;
    try {
      pending = _store.save(jobId: jobId, answers: jsonEncode(answers));
    } on BridgeError catch (error) {
      return Future.error(_exception(error));
    }
    return _said(pending.finished()).then(_draft);
  }

  @override
  Stream<Draft?> watch(String jobId) {
    late final BridgeObservation observation;
    StreamSubscription<BridgeChange>? changes;
    late final StreamController<Draft?> updates;
    updates = StreamController(
      onListen: () {
        observation = _store.observe(jobId: jobId);
        changes = observation.listen().listen((change) {
          final error = change.error;
          if (error != null) {
            updates.addError(_exception(error));
          } else {
            updates.add(change.draft == null ? null : _draft(change.draft!));
          }
        });
      },
      onCancel: () async {
        // Lets go in Rust first. The generated stream wouldn't do that when it's cancelled.
        observation.cancel();
        await changes?.cancel();
      },
    );
    return updates.stream;
  }

  @override
  Future<int> observerCount() async => _store.observerCount();

  @override
  Future<void> close() => _store.close();
}

final class _Forms implements FormSource {
  _Forms(this._experiment);
  final BridgeExperiment _experiment;

  @override
  Future<FormDefinition?> cached([int? operationVersion]) async {
    final form = await _said(_experiment.cachedForm(version: operationVersion));
    return form == null ? null : _form(form);
  }

  @override
  Future<FormDefinition> refresh() async => _form(await _said(_experiment.refreshForm()));

  static FormDefinition _form(BridgeForm form) => FormDefinition(
    revision: form.revision,
    operationVersion: form.operationVersion,
    title: form.title,
    fields: [
      for (final field in form.fields)
        FormFieldDefinition(
          key: field.key,
          kind: field.kind,
          label: field.label,
          required: field.required_,
          options: [for (final option in field.options) (value: option.value, label: option.label)],
          maxLength: field.maxLength,
        ),
    ],
  );
}

final class _Outbox implements CommandOutbox {
  _Outbox(this._experiment);
  final BridgeExperiment _experiment;

  @override
  Future<String> queue(String jobId, Object? answers) =>
      _said(_experiment.queue(jobId: jobId, answers: jsonEncode(answers)));

  @override
  Future<String?> send(String jobId) => _said(_experiment.send(jobId: jobId));

  @override
  Future<String?> outcome(String jobId) => _said(_experiment.outcome(jobId: jobId));
}

Draft _draft(BridgeDraft draft) =>
    Draft(jobId: draft.jobId, answers: jsonDecode(draft.answers), version: draft.version);

StoreException _exception(BridgeError error) => StoreException(
  error.message,
  kind: switch (error.kind) {
    'open' => StoreErrorKind.open,
    'too_new' => StoreErrorKind.tooNew,
    'closed' => StoreErrorKind.closed,
    _ => StoreErrorKind.database,
  },
);

/// The generated error has no words of its own when it's printed.
Future<T> _said<T>(Future<T> answer) async {
  try {
    return await answer;
  } on BridgeError catch (error) {
    throw _exception(error);
  }
}
