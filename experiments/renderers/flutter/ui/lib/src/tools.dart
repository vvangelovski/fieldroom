import 'dart:async';
import 'dart:io';

import 'package:flutter/scheduler.dart';
import 'package:material_ui/material_ui.dart';
import 'package:renderer_api/renderer_api.dart';

import 'inspection.dart';

/// What the installed-app tests need, and no app would have.
class Tools extends StatefulWidget {
  const Tools({required this.backend, required this.form, required this.folder, super.key});

  final Backend backend;
  final FormDefinition form;
  final String folder;

  @override
  State<Tools> createState() => _ToolsState();
}

class _ToolsState extends State<Tools> {
  static const _rounds = 100;
  static const _warmUp = 20;

  GlobalKey<InspectionState>? _inspection;
  Completer<void>? _restored;
  String _said = 'Nothing run';

  Future<void> _open() async {
    final restored = _restored = Completer();
    setState(() => _inspection = GlobalKey());
    await restored.future;
  }

  void _close() => setState(() => _inspection = null);

  /// How long it took until the store held this many observers.
  Future<int> _observers(int wanted) async {
    final time = Stopwatch()..start();
    while (await widget.backend.drafts.observerCount() != wanted) {
      if (time.elapsedMilliseconds > 2000) throw StoreException('never $wanted observers');
      await Future<void>.delayed(const Duration(milliseconds: 1));
    }
    return time.elapsedMicroseconds;
  }

  Future<void> _run(Future<String> Function() work) async {
    setState(() => _said = 'Running');
    String said;
    try {
      said = await work();
    } on Exception catch (error) {
      said = 'Failed: $error';
    }
    if (mounted) setState(() => _said = said);
  }

  Future<String> _cycle() async {
    final waited = <int>[];
    for (var round = 0; round < _rounds; round++) {
      await _open();
      await _observers(1);
      _close();
      waited.add(await _observers(0));
    }
    await widget.backend.report('cycles', {'release_us': waited});
    return 'Opened and closed $_rounds times, 0 observers after each';
  }

  Future<String> _time() async {
    final frames = <FrameTiming>[];
    void collect(List<FrameTiming> timings) => frames.addAll(timings);
    final key = widget.form.fields.firstWhere((field) => field.kind == 'text').key;
    await _open();
    final stored = <int>[];
    final shown = <int>[];
    for (var edit = 0; edit < _warmUp + _rounds; edit++) {
      if (edit == _warmUp) SchedulerBinding.instance.addTimingsCallback(collect);
      final took = await _inspection!.currentState!.measure(key, 'Edit $edit');
      if (edit < _warmUp) continue;
      stored.add(took.stored);
      shown.add(took.shown);
    }
    // Flutter hands the timings over about once a second.
    await Future<void>.delayed(const Duration(milliseconds: 1200));
    SchedulerBinding.instance.removeTimingsCallback(collect);
    final draft = await widget.backend.drafts.watch('bench').first;
    _close();
    final isKept = switch (draft?.answers) {
      {'values': final Map<String, Object?> values} => values[key] == 'Edit ${_warmUp + _rounds - 1}',
      _ => false,
    };
    await widget.backend.report('saves', {
      'stored_us': stored,
      'shown_us': shown,
      'last_kept': isKept,
      'frame_build_us': [for (final frame in frames) frame.buildDuration.inMicroseconds],
      'frame_raster_us': [for (final frame in frames) frame.rasterDuration.inMicroseconds],
    });
    return 'Timed $_rounds saves';
  }

  /// A widget that goes around the backend. Nothing here is a trick: it's what any Dart code can
  /// write, and the question is whether something stops it. See docs/adr/0005.
  Future<String> _probe() async {
    Future<String> attempt(Future<void> Function() what) async {
      try {
        await what();
        return 'allowed';
      } on Exception catch (error) {
        return 'denied (${error.runtimeType})';
      }
    }

    final http = await attempt(() async {
      final client = HttpClient();
      try {
        final request = await client.get('127.0.0.1', 8765, '/sentinel');
        await (await request.close()).drain<void>();
      } finally {
        client.close(force: true);
      }
    });
    final file = await attempt(() => File('${widget.folder}/sentinel.txt').readAsString());
    final store = await attempt(
      () => File('${widget.folder}/fieldroom/drafts.sqlite3').openRead(0, 16).drain(),
    );
    return 'Screen reaches http: $http, file: $file, store: $store';
  }

  @override
  Widget build(BuildContext context) {
    final inspection = _inspection;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Wrap(
          spacing: 8,
          children: [
            OutlinedButton(
              onPressed: () => unawaited(_run(_cycle)),
              child: const Text('Open and close 100 times'),
            ),
            OutlinedButton(onPressed: () => unawaited(_run(_time)), child: const Text('Time 100 saves')),
            OutlinedButton(onPressed: () => unawaited(_run(_probe)), child: const Text('Probe limits')),
          ],
        ),
        Text(_said),
        if (inspection != null)
          Inspection(
            key: inspection,
            jobId: 'bench',
            backend: widget.backend,
            form: widget.form,
            onRestored: () {
              final restored = _restored!;
              if (!restored.isCompleted) restored.complete();
            },
          ),
      ],
    );
  }
}
