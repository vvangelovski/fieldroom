import 'package:renderer_dart_core/renderer_dart_core.dart';
import 'package:renderer_ui/renderer_ui.dart';

/// Candidate C: the shared screens, over a core in Dart.
Future<void> main() => runInspections(
  (folder) async =>
      DartBackend(folder: folder, server: Uri.parse('http://127.0.0.1:8765'), buildId: buildId),
);
