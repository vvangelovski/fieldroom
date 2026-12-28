import 'package:flutter_rust_bridge_hooks/flutter_rust_bridge_hooks.dart';

/// Compiles the crate in rust/ whenever Dart or Flutter builds something that uses this package.
Future<void> main(List<String> arguments) => build(
  arguments,
  (input, output) =>
      const FlutterRustBridgeNativeAssetsBuilder(cratePath: 'rust').run(input: input, output: output),
);
