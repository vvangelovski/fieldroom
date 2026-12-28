/// The screens of the renderer comparison in Flutter. Candidates B and C show exactly these, and
/// differ in the backend that their main() opens.
library;

import 'dart:async';

import 'package:flutter/widgets.dart';
import 'package:path_provider/path_provider.dart';
import 'package:renderer_api/renderer_api.dart';

import 'src/app.dart';

export 'src/app.dart' show InspectionsApp;
export 'src/inspection.dart' show Inspection, InspectionState;

/// Which build this is, from `--dart-define=BUILD_ID=…`. The screen shows it.
const buildId = String.fromEnvironment('BUILD_ID', defaultValue: 'unnamed');

/// Starts the app on the backend that `open` makes below the app's own folder.
Future<void> runInspections(Future<Backend> Function(String folder) open) async {
  WidgetsFlutterBinding.ensureInitialized();
  final folder = await getApplicationSupportDirectory();
  runApp(InspectionsApp(backend: await open(folder.path), folder: folder.path));
}
