import 'dart:convert';
import 'dart:io';

import 'package:renderer_api/renderer_api.dart';

import 'definition.dart';
import 'http.dart';

/// The same cache as `Forms` in ../rust/src/forms.rs, in the same file format: the last usable
/// definition for each version of the operation.
final class CachedForms implements FormSource {
  CachedForms(this._folder, this._server);

  final Directory _folder;
  final Uri _server;
  static const _timeout = Duration(seconds: 5);

  /// One refresh at a time, so an older answer can't replace a newer one.
  Future<void> _last = Future.value();

  File get _file => File('${_folder.path}/forms.json');

  @override
  Future<FormDefinition?> cached([int? operationVersion]) async {
    final cache = await _read();
    final json = cache.definitions['${operationVersion ?? cache.current}'];
    return json == null ? null : readDefinition(json as Map<String, Object?>);
  }

  @override
  Future<FormDefinition> refresh() {
    final done = _last.then((_) => _refresh());
    _last = done.then((_) {}, onError: (_) {});
    return done;
  }

  Future<FormDefinition> _refresh() async {
    final List<int> body;
    try {
      final answer = await ask(_server, 'GET', '/definition', limit: maxDefinitionBytes, timeout: _timeout);
      if (answer.status != 200) throw HttpException('status ${answer.status}');
      body = answer.body;
    } on Exception catch (error) {
      throw StoreException("the server can't be reached: ${_short(error)}");
    }
    try {
      final (:form, :json) = parseDefinition(body);
      final cache = await _read();
      await _write(form.operationVersion, {...cache.definitions, '${form.operationVersion}': json});
      return form;
    } on DefinitionException catch (error) {
      throw StoreException("the new form can't be used: $error");
    } on FileSystemException catch (error) {
      throw StoreException("the form can't be kept: ${_short(error)}");
    }
  }

  Future<void> report(String name, Map<String, Object?> data) async {
    await ask(_server, 'POST', '/event', body: {...data, 'name': name}, limit: 1024, timeout: _timeout);
  }

  Future<({int current, Map<String, Object?> definitions})> _read() async {
    if (!await _file.exists()) return (current: 0, definitions: const <String, Object?>{});
    try {
      final json = jsonDecode(await _file.readAsString()) as Map<String, Object?>;
      return (current: json['current']! as int, definitions: json['definitions']! as Map<String, Object?>);
    } on Exception {
      throw const StoreException("the form can't be kept: the cache is damaged");
    }
  }

  /// Replaces the file as a whole, so a crash leaves the one before.
  Future<void> _write(int current, Map<String, Object?> definitions) async {
    await _folder.create(recursive: true);
    final next = File('${_file.path}.new');
    await next.writeAsString(jsonEncode({'current': current, 'definitions': definitions}), flush: true);
    await next.rename(_file.path);
  }
}

String _short(Exception error) => switch (error) {
  SocketException(:final osError, :final message) => osError?.message ?? message,
  FileSystemException(:final osError, :final message) => osError?.message ?? message,
  HttpException(:final message) => message,
  _ => '${error.runtimeType}',
};
