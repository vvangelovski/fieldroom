import 'dart:convert';

import 'package:renderer_api/renderer_api.dart';

/// The largest definition that's read, in bytes.
const maxDefinitionBytes = 64 * 1024;
const _maxFields = 50;
const _maxOptions = 50;

/// Why a definition was refused. `code` is the name that the shared fixtures use.
final class DefinitionException implements Exception {
  const DefinitionException(this.code, this.message);
  final String code;
  final String message;
  @override
  String toString() => message;
}

/// Reads and checks a definition, as `Definition::parse` in ../rust/src/definition.rs does.
/// Either all of it can be used, or none.
({FormDefinition form, Map<String, Object?> json}) parseDefinition(List<int> bytes) {
  if (bytes.length > maxDefinitionBytes) {
    throw const DefinitionException('too_large', "it's larger than $maxDefinitionBytes bytes");
  }
  final Object? json;
  try {
    json = jsonDecode(utf8.decode(bytes));
  } on FormatException {
    throw const DefinitionException('not_json', "it isn't complete JSON");
  }
  if (json is! Map<String, Object?> || json['format'] != 1) {
    throw const DefinitionException('unknown_format', "it's written for a newer app");
  }
  return (form: readDefinition(json), json: json);
}

FormDefinition readDefinition(Map<String, Object?> json) {
  _need<String>(json, 'resource');
  _need<String>(json, 'operation');
  final fields = [
    for (final field in _need<List<Object?>>(json, 'fields'))
      _field(field is Map<String, Object?> ? field : throw _invalid('a field is an object')),
  ];
  if (fields.isEmpty || fields.length > _maxFields) throw _invalid('a form has 1 to $_maxFields fields');
  final keys = <String>{};
  for (final field in fields) {
    if (!keys.add(field.key)) throw DefinitionException('duplicate_key', 'two fields are called ${field.key}');
  }
  return FormDefinition(
    revision: _need(json, 'revision'),
    operationVersion: _need(json, 'operation_version'),
    title: _need(json, 'title'),
    fields: fields,
  );
}

FormFieldDefinition _field(Map<String, Object?> json) {
  final key = _need<String>(json, 'key');
  final kind = _need<String>(json, 'kind');
  final options = [
    for (final option in json.containsKey('options') ? _need<List<Object?>>(json, 'options') : const <Object?>[])
      option is Map<String, Object?>
          ? (value: _need<String>(option, 'value'), label: _need<String>(option, 'label'))
          : throw _invalid('an option is an object'),
  ];
  final maxLength = json['max_length'] == null ? null : _need<int>(json, 'max_length');
  if (kind == 'text' && maxLength == null) throw _invalid('$key has no max_length');
  if (kind == 'choice') {
    if (options.isEmpty || options.length > _maxOptions) throw _invalid('$key needs 1 to $_maxOptions options');
    if ({for (final option in options) option.value}.length != options.length) {
      throw _invalid('$key has an option twice');
    }
  }
  return FormFieldDefinition(
    key: key,
    kind: kind,
    label: _need(json, 'label'),
    required: _need(json, 'required'),
    options: options,
    maxLength: maxLength,
  );
}

T _need<T>(Map<String, Object?> json, String key) => switch (json[key]) {
  final int number when number < 0 => throw _invalid('$key is negative'),
  final T value => value,
  _ => throw _invalid('$key is missing, or of the wrong type'),
};

DefinitionException _invalid(String reason) => DefinitionException('invalid', reason);
