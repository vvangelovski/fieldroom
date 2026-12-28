import 'package:renderer_bridge/renderer_bridge.dart';
import 'package:renderer_ui/renderer_ui.dart';

/// Candidate B: the shared screens, over fieldroom-core in Rust.
Future<void> main() => runInspections((folder) async {
  await loadRust();
  return RustBackend.open(folder: folder, buildId: buildId);
});
