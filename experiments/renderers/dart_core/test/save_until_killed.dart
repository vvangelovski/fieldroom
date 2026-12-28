// Not a test: drafts_test.dart runs it as a process, and kills it.
import 'dart:io';

import 'package:renderer_dart_core/renderer_dart_core.dart';

Future<void> main(List<String> arguments) async {
  final store = DriftDrafts(File(arguments.single));
  for (var number = 1; ; number++) {
    await store.save('17', number);
    stdout.writeln('saved $number');
    await stdout.flush();
  }
}
