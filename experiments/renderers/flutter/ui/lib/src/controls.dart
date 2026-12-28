import 'package:flutter/foundation.dart' show defaultTargetPlatform;
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:renderer_api/renderer_api.dart';

/// One choice out of a few. One stop of the Tab key, and the arrows go through it.
class Choices extends StatelessWidget {
  const Choices({required this.field, required this.value, required this.onChanged, super.key});

  final FormFieldDefinition field;
  final String? value;

  /// `null` if nothing can be changed.
  final ValueChanged<String>? onChanged;

  @override
  Widget build(BuildContext context) {
    // Kept and shown, but never replaced by another option.
    final isGone = value != null && !field.options.any((option) => option.value == value);
    return Semantics(
      container: true,
      explicitChildNodes: true,
      label: field.label,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          ExcludeSemantics(child: Text(field.label, style: Theme.of(context).textTheme.labelLarge)),
          if (isGone)
            Text('Your earlier answer “$value” is no longer offered. It’s kept until you choose again.'),
          RadioGroup<String>(
            groupValue: value,
            onChanged: (value) {
              if (value != null) onChanged?.call(value);
            },
            child: Column(
              children: [
                for (final option in field.options)
                  RadioListTile<String>(
                    key: ValueKey(option.value),
                    value: option.value,
                    enabled: onChanged != null,
                    title: Text(option.label),
                    contentPadding: EdgeInsets.zero,
                    dense: true,
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// A text of several lines. Its label stays above it once there's text.
class NotesField extends StatelessWidget {
  const NotesField({required this.field, required this.controller, required this.onChanged, super.key});

  final FormFieldDefinition field;
  final TextEditingController controller;

  /// `null` if nothing can be changed.
  final ValueChanged<String>? onChanged;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 8),
    child: _named(
      TextField(
        controller: controller,
        onChanged: onChanged,
        readOnly: onChanged == null,
        minLines: 3,
        maxLines: 5,
        inputFormatters: [CodePointLimit(field.maxLength!)],
        decoration: InputDecoration(
          labelText: field.label,
          floatingLabelBehavior: FloatingLabelBehavior.always,
          border: const OutlineInputBorder(),
        ),
      ),
    ),
  );

  /// In macOS's accessibility tree, Flutter 3.50.4 gives a text field no name, and no text before it
  /// had the focus. So a group around it has both there. Elsewhere they would be read twice.
  Widget _named(Widget child) => defaultTargetPlatform == TargetPlatform.macOS
      ? ListenableBuilder(
          listenable: controller,
          builder: (_, child) => Semantics(
            label: field.label,
            value: controller.text,
            container: true,
            explicitChildNodes: true,
            child: child,
          ),
          child: child,
        )
      : child;
}

/// Counts as Django's `max_length` does. Flutter's own `maxLength` counts what looks like one
/// character, so 1,000 of the emoji 👩‍🔧 would fit, which are 3,000 to the server.
class CodePointLimit extends TextInputFormatter {
  CodePointLimit(this.max);

  final int max;

  @override
  TextEditingValue formatEditUpdate(TextEditingValue before, TextEditingValue after) {
    if (after.text.runes.length <= max) return after;
    // Cutting what an input method is still composing would end it. It's cut when that's done.
    if (after.composing.isValid) return after;
    // What was typed or pasted is what gives way, not the text after it.
    final end = after.selection.isValid ? after.selection.end : after.text.length;
    final rest = after.text.substring(end);
    final fits = max - rest.runes.length;
    final kept = StringBuffer();
    var count = 0;
    for (final character in after.text.substring(0, end).characters) {
      count += character.runes.length;
      if (count > fits) break;
      kept.write(character);
    }
    return TextEditingValue(
      text: '$kept$rest',
      selection: TextSelection.collapsed(offset: kept.length),
    );
  }
}

/// What happened to the person's work. Screen readers hear when it changes.
class StatusLine extends StatelessWidget {
  const StatusLine(this.text, {super.key});

  final String text;

  @override
  Widget build(BuildContext context) => Semantics(
    container: true,
    liveRegion: true,
    child: Padding(padding: const EdgeInsets.symmetric(vertical: 4), child: Text(text)),
  );
}
