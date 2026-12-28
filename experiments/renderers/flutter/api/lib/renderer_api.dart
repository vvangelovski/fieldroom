/// What the shared Flutter screens ask of a backend. There are two: Rust behind generated
/// bindings, and Dart with Drift. This library knows neither, and doesn't know Flutter.
library;

/// Answers as they were last saved for a job.
final class Draft {
  const Draft({required this.jobId, required this.answers, required this.version});

  final String jobId;

  /// Any JSON value, as it was given to [DraftRepository.save].
  final Object? answers;

  /// How many times it was saved on this device.
  final int version;

  @override
  String toString() => 'Draft $jobId, version $version'; // Never the answers.
}

/// Why a backend couldn't do something, in words for a person.
final class StoreException implements Exception {
  const StoreException(this.message, {this.kind = StoreErrorKind.database});

  final StoreErrorKind kind;
  final String message;

  @override
  String toString() => message;
}

/// The cases of `StoreError` in fieldroom-core.
enum StoreErrorKind { open, tooNew, database, closed }

/// The drafts of one app.
abstract interface class DraftRepository {
  /// The draft of a job as it's stored now, `null` without one, and again after each commit that
  /// changed it. A failure to read is an error of the stream. Cancelling lets go of the observer.
  Stream<Draft?> watch(String jobId);

  /// Completes once the answers are on the disk. Saves are stored in the order of the calls,
  /// which holds from the moment this is called, not from when somebody awaits it.
  Future<Draft> save(String jobId, Object? answers);

  /// How many observers the store holds.
  Future<int> observerCount();

  /// Finishes the saves that were asked for, then closes the database.
  Future<void> close();
}

/// A form as the server describes it.
final class FormDefinition {
  const FormDefinition({
    required this.revision,
    required this.operationVersion,
    required this.title,
    required this.fields,
  });

  final String revision;

  /// Changes when the answers mean something else.
  final int operationVersion;
  final String title;
  final List<FormFieldDefinition> fields;
}

/// One control.
final class FormFieldDefinition {
  const FormFieldDefinition({
    required this.key,
    required this.kind,
    required this.label,
    required this.required,
    this.options = const [],
    this.maxLength,
  });

  final String key;
  final String kind;
  final String label;
  final bool required;
  final List<({String value, String label})> options;

  /// In Unicode code points, as Django counts.
  final int? maxLength;

  bool get isSupported => kind == 'choice' || kind == 'text';
}

/// Where forms come from.
abstract interface class FormSource {
  /// The cached form of this version of the operation, or the current one.
  Future<FormDefinition?> cached([int? operationVersion]);

  /// Asks the server. The form is on the disk before this completes. Throws a [StoreException],
  /// and then everything stays as it was.
  Future<FormDefinition> refresh();
}

/// The offline command experiment. One command for each job, for a made-up account.
abstract interface class CommandOutbox {
  /// Completes with what's known about the command once it's stored.
  Future<String> queue(String jobId, Object? answers);

  /// Sends what's queued. Completes with what's known about the job's command afterwards.
  Future<String?> send(String jobId);

  /// What's known about the job's command, `null` without one.
  Future<String?> outcome(String jobId);
}

/// Everything a backend gives to the screens.
abstract interface class Backend {
  DraftRepository get drafts;
  FormSource get forms;
  CommandOutbox get commands;

  /// Which build this is.
  String get buildId;

  /// Tells the test server something. Never what somebody typed.
  Future<void> report(String name, Map<String, Object?> data);
}
