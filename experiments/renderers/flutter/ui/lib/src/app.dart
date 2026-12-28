import 'dart:async';
import 'dart:io' show pid;

import 'package:material_ui/material_ui.dart';
import 'package:renderer_api/renderer_api.dart';

import 'inspection.dart';
import 'tools.dart';

// Made up, as in examples/inspections.
const _jobs = [
  (id: 'demo-17', asset: 'Conveyor 4, east hall'),
  (id: 'demo-18', asset: 'Pump 2, boiler room'),
];

class InspectionsApp extends StatelessWidget {
  const InspectionsApp({required this.backend, required this.folder, super.key});

  final Backend backend;

  /// The app's own folder, which only the capability probe looks at.
  final String folder;

  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'Fieldroom renderer experiment',
    theme: ThemeData(colorSchemeSeed: const Color(0xff2f5d50)),
    home: Scaffold(body: SafeArea(child: _Home(backend, folder))),
  );
}

class _Home extends StatefulWidget {
  const _Home(this.backend, this.folder);

  final Backend backend;
  final String folder;

  @override
  State<_Home> createState() => _HomeState();
}

class _HomeState extends State<_Home> {
  FormDefinition? _form;
  String _message = 'Looking for a form';
  int _job = 0;
  bool _isOpen = true;
  bool _hasTools = false;
  bool _hasReported = false;
  String _diagnostics = 'Not checked';

  @override
  void initState() {
    super.initState();
    unawaited(_start());
  }

  /// The last form that worked. The server is only asked by itself if there never was one.
  Future<void> _start() async {
    try {
      final form = await widget.backend.forms.cached();
      if (form == null) return await _reload();
      setState(() {
        _form = form;
        _message = 'Form ${form.revision}, from this device';
      });
    } on StoreException catch (error) {
      setState(() => _message = 'No form: $error');
    }
  }

  Future<void> _reload() async {
    String message;
    var form = _form;
    try {
      form = await widget.backend.forms.refresh();
      message = 'Form ${form.revision}, from the server';
    } on StoreException catch (error) {
      message = form == null ? 'No form: $error' : 'Form ${form.revision} stays: $error';
    }
    if (!mounted) return;
    setState(() {
      _form = form;
      _message = message;
    });
  }

  Future<void> _check() async {
    final observers = await widget.backend.drafts.observerCount();
    setState(() => _diagnostics = 'Process $pid, observers: $observers');
  }

  void _restored() {
    if (_hasReported) return;
    _hasReported = true;
    unawaited(widget.backend.report('ready', {'process': pid}).catchError((Object _) {}));
  }

  @override
  Widget build(BuildContext context) {
    final form = _form;
    final job = _jobs[_job];
    return SingleChildScrollView(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Semantics(header: true, child: Text(job.asset, style: Theme.of(context).textTheme.headlineSmall)),
          if (_hasTools && form != null)
            Tools(backend: widget.backend, form: form, folder: widget.folder)
          else if (_isOpen && form != null)
            Inspection(
              key: ValueKey(job.id),
              jobId: job.id,
              backend: widget.backend,
              form: form,
              onRestored: _restored,
            ),
          Wrap(
            spacing: 8,
            children: [
              OutlinedButton(
                onPressed: () => setState(() => _isOpen = !_isOpen),
                child: Text(_isOpen ? 'Close inspection' : 'Open inspection'),
              ),
              OutlinedButton(
                onPressed: () => setState(() => _job = 1 - _job),
                child: const Text('Other job'),
              ),
              OutlinedButton(onPressed: () => unawaited(_reload()), child: const Text('Reload form')),
              OutlinedButton(onPressed: () => unawaited(_check()), child: const Text('Check observers')),
              OutlinedButton(
                onPressed: () => setState(() => _hasTools = !_hasTools),
                child: Text(_hasTools ? 'Close tools' : 'Test tools'),
              ),
            ],
          ),
          Text(_message),
          Text(_diagnostics),
          Text('Build ${widget.backend.buildId}'),
        ],
      ),
    );
  }
}
