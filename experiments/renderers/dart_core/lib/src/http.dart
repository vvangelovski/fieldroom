import 'dart:async';
import 'dart:convert';
import 'dart:io';

/// One request to the local test server, over a connection of its own. Reads at most [limit]
/// bytes of the answer and one more, so the caller can tell that it was too much.
Future<({int status, List<int> body})> ask(
  Uri server,
  String method,
  String path, {
  Object? body,
  required int limit,
  required Duration timeout,
}) async {
  final client = HttpClient()..connectionTimeout = timeout;
  try {
    return await () async {
      final request = await client.openUrl(method, server.resolve(path));
      request.followRedirects = false;
      if (body != null) {
        final bytes = utf8.encode(jsonEncode(body));
        // Dart sends it in chunks otherwise, which the test server doesn't read.
        request.contentLength = bytes.length;
        request.add(bytes);
      }
      final response = await request.close();
      final read = <int>[];
      await for (final chunk in response) {
        read.addAll(chunk.take(limit + 1 - read.length));
        if (read.length > limit) break;
      }
      return (status: response.statusCode, body: read);
    }().timeout(timeout);
  } finally {
    client.close(force: true);
  }
}
