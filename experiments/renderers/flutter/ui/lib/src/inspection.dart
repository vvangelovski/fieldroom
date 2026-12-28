import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:renderer_api/renderer_api.dart';

import 'controls.dart';

/// The form of one inspection. The backend owns what's stored; this owns what's being typed.
class Inspection extends StatefulWidget {
  const Inspection({
    required this.jobId,
    required this.backend,
    required this.form,
    this.onRestored,
    super.key,
  });

  final String jobId;
  final Backend backend;

  /// The form that the server uses now, as far as the device knows.
  final FormDefinition form;

  /// Called once what's stored is on the screen and can be edited.
  final VoidCallback? onRestored;

  @override
  State<Inspection> createState() => InspectionState();
}

class InspectionState extends State<Inspection> {
  StreamSubscription<Draft?>? _drafts;
  final _texts = <String, TextEditingController>{};

  /// What's on the screen. It's older than [Inspection.form] while a draft needs a review, or for
  /// as long as an input method composes a text.
  late FormDefinition _shown = widget.form;

  /// The answers by their keys, with those of fields that this form doesn't have.
  Map<String, Object?> _values = {};

  /// Which version of the operation the answers are for. `null` while there are none.
  int? _version;

  /// The answers that a new version of the form replaced.
  Object? _previous;

  /// Whether what's stored has arrived. Until then nothing is saved: a draft with only what was
  /// typed meanwhile would replace the other answers.
  bool _isRestored = false;

  /// Counts what the person changed here. The answer to an older save says nothing about newer text.
  int _edits = 0;
  bool _failed = false;
  String _status = 'Loading';
  String? _check;
  String? _command;

  bool get _needsReview => _version != null && _version != widget.form.operationVersion;

  /// Fields that this app can't show, and that the form isn't complete without.
  Iterable<FormFieldDefinition> get _missingControls =>
      _shown.fields.where((field) => field.required && !field.isSupported);

  @override
  void initState() {
    super.initState();
    _listen();
    unawaited(_readCommand());
  }

  void _listen() {
    unawaited(_drafts?.cancel());
    _drafts = widget.backend.drafts
        .watch(widget.jobId)
        .listen(
          (draft) => unawaited(_restore(draft)),
          onError: (Object error) {
            if (_isRestored) return;
            setState(() {
              _failed = true;
              _status = 'Can’t read the draft: $error';
            });
          },
        );
  }

  @override
  void didUpdateWidget(Inspection oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.form != widget.form) _show();
  }

  @override
  void dispose() {
    unawaited(_drafts?.cancel());
    for (final text in _texts.values) {
      text.dispose();
    }
    super.dispose();
  }

  /// Brings the new form to the screen, unless that would disturb somebody.
  void _show() {
    if (_needsReview) return; // The answers stay in the form that they were given in.
    if (_texts.values.any((text) => text.value.composing.isValid)) return; // See _composed.
    _shown = widget.form;
    _check = null;
  }

  Future<void> _restore(Draft? draft) async {
    // What the person typed since is newer than anything stored.
    if (_isRestored && _edits > 0) return;
    final stored = switch (draft?.answers) {
      final Map<String, Object?> stored => stored,
      _ => const <String, Object?>{},
    };
    // Without an envelope it's from the app of milestone 0, whose form was version 1.
    final (values, version) = switch (stored) {
      {'values': final Map<String, Object?> values, 'operation_version': final int version} => (
        values,
        version,
      ),
      _ => (stored, 1),
    };
    FormDefinition? older;
    if (draft != null && version != widget.form.operationVersion) {
      try {
        older = await widget.backend.forms.cached(version);
      } on StoreException {
        older = null; // The answers are shown in the form there is, and can't be changed.
      }
    }
    if (!mounted || _isRestored && _edits > 0) return;
    final typed = _values;
    setState(() {
      if (_isRestored || typed.isEmpty) {
        _values = {...values};
        _version = draft == null ? null : version;
        _previous = stored['previous'];
        _shown = older ?? widget.form;
        _status = switch (draft) {
          null => 'Not started',
          _ when _needsReview =>
            'These answers are for version $version of the form. The server uses version '
                '${widget.form.operationVersion} now. Please review them.',
          _ => 'Saved on device',
        };
      } else if (older == null) {
        _values = {...values, ...typed};
        _previous = stored['previous'];
      } else {
        // Answers to two versions of the form are never mixed. The older ones stay in the draft.
        _previous = {'operation_version': version, 'values': values};
      }
      for (final MapEntry(:key, :value) in _texts.entries) {
        if (value.text != _text(key)) value.text = _text(key);
      }
      _failed = false;
    });
    final isFirst = !_isRestored;
    _isRestored = true;
    if (!isFirst) return;
    if (typed.isNotEmpty) unawaited(_save());
    final onRestored = widget.onRestored;
    if (onRestored != null) WidgetsBinding.instance.addPostFrameCallback((_) => onRestored());
  }

  String _text(String key) => switch (_values[key]) {
    final String text => text,
    _ => '',
  };

  TextEditingController _controller(String key) => _texts.putIfAbsent(key, () {
    final controller = TextEditingController(text: _text(key));
    controller.addListener(() {
      final isWaiting = _shown != widget.form && !_needsReview;
      if (isWaiting && !controller.value.composing.isValid) setState(_show);
    });
    return controller;
  });

  Future<void> _change(String key, String value) {
    _values = {..._values, key: value};
    return _save();
  }

  Future<void> _save() async {
    final edit = ++_edits;
    _version = _shown.operationVersion;
    if (!_isRestored) {
      setState(() => _status = 'Draft, not saved yet');
      return; // _restore saves it.
    }
    final saving = widget.backend.drafts.save(widget.jobId, {
      'revision': _shown.revision,
      'operation_version': _version,
      'values': _values,
      'previous': ?_previous,
    });
    setState(() {
      _status = 'Draft, not saved yet';
      _check = null;
      _failed = false;
    });
    String? failure;
    try {
      await saving;
    } on StoreException catch (error) {
      failure = error.message;
    }
    if (!mounted || edit != _edits) return;
    setState(() {
      _failed = failure != null;
      _status = failure == null ? 'Saved on device' : 'Not saved: $failure';
    });
  }

  /// The person decided. The old answers stay in the draft, but nowhere among the new ones.
  void _startAgain() {
    _previous = {'operation_version': _version, 'values': _values};
    _values = {};
    _version = widget.form.operationVersion;
    for (final text in _texts.values) {
      text.clear();
    }
    _show();
    unawaited(_save());
  }

  /// Only what the device can tell. Django decides.
  bool _review() {
    final missing = [
      for (final field in _shown.fields)
        if (field.required && !_isAnswered(field)) field.label,
    ];
    setState(
      () => _check = missing.isEmpty
          ? 'Complete on this device. The server hasn’t checked it.'
          : 'Missing: ${missing.join(', ')}',
    );
    return missing.isEmpty;
  }

  bool _isAnswered(FormFieldDefinition field) => switch (field.kind) {
    'choice' => field.options.any((option) => option.value == _values[field.key]),
    _ => _text(field.key).isNotEmpty,
  };

  Future<void> _readCommand() => _tellCommand(widget.backend.commands.outcome(widget.jobId));

  Future<void> _tellCommand(Future<String?> asked) async {
    String? said;
    try {
      said = switch (await asked) {
        null => null,
        'queued' => 'Queued on device',
        'uncertain' => 'Sent, without an answer yet',
        'accepted' => 'Accepted by the server',
        'stale' => 'The job changed meanwhile. Needs a review',
        'revoked' => 'Not accepted: access was removed',
        final other => 'Not accepted: $other',
      };
    } on StoreException catch (error) {
      said = 'Not queued: $error';
    }
    if (mounted) setState(() => _command = said);
  }

  /// For the measurements: types like a person does, through the same code. How long it took until
  /// the store acknowledged it, and until a frame showed that.
  Future<({int stored, int shown})> measure(String key, String text) async {
    final time = Stopwatch()..start();
    _controller(key).text = text;
    await _change(key, text);
    final stored = time.elapsedMicroseconds;
    await WidgetsBinding.instance.endOfFrame;
    return (stored: stored, shown: time.elapsedMicroseconds);
  }

  @override
  Widget build(BuildContext context) {
    final canEdit = !_needsReview;
    final isBlocked = _missingControls.isNotEmpty || _needsReview;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(_shown.title, style: Theme.of(context).textTheme.titleMedium),
        for (final field in _shown.fields)
          // The key moves the control with its focus and its text when the order changes.
          KeyedSubtree(
            key: ValueKey(field.key),
            child: switch (field.kind) {
              'choice' => Choices(
                field: field,
                value: _values[field.key] as String?,
                onChanged: canEdit ? (value) => unawaited(_change(field.key, value)) : null,
              ),
              'text' => NotesField(
                field: field,
                controller: _controller(field.key),
                onChanged: canEdit ? (value) => unawaited(_change(field.key, value)) : null,
              ),
              _ => Text('This app can’t show “${field.label}” (${field.kind}). Your other answers are kept.'),
            },
          ),
        StatusLine(_status),
        if (_failed)
          OutlinedButton(
            onPressed: () => _isRestored ? unawaited(_save()) : _listen(),
            child: const Text('Save again'),
          ),
        if (_needsReview)
          OutlinedButton(onPressed: _startAgain, child: const Text('Start again with the new form')),
        Wrap(
          spacing: 8,
          children: [
            OutlinedButton(onPressed: isBlocked ? null : _review, child: const Text('Check answers')),
            OutlinedButton(
              onPressed: isBlocked
                  ? null
                  : () {
                      if (_review()) {
                        unawaited(_tellCommand(widget.backend.commands.queue(widget.jobId, _values)));
                      }
                    },
              child: const Text('Queue'),
            ),
            OutlinedButton(
              onPressed: () => unawaited(_tellCommand(widget.backend.commands.send(widget.jobId))),
              child: const Text('Send queued'),
            ),
          ],
        ),
        if (_check case final check?) StatusLine(check),
        if (_command case final command?) StatusLine(command),
      ],
    );
  }
}
