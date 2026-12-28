// How the screen behaves when a store answers late, in another order, or not at all. The store here
// is scripted, so this shows nothing about persistence: the contract tests and the installed apps do.
import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:ui' show CheckedState;

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:renderer_api/renderer_api.dart';
import 'package:renderer_ui/renderer_ui.dart';
import 'package:renderer_ui/src/controls.dart';

FormDefinition fixture(String name) {
  final json = jsonDecode(File('../../fixtures/$name.json').readAsStringSync()) as Map<String, Object?>;
  return FormDefinition(
    revision: json['revision']! as String,
    operationVersion: json['operation_version']! as int,
    title: json['title']! as String,
    fields: [
      for (final field in (json['fields']! as List<Object?>).cast<Map<String, Object?>>())
        FormFieldDefinition(
          key: field['key']! as String,
          kind: field['kind']! as String,
          label: field['label']! as String,
          required: field['required']! as bool,
          options: [
            for (final option in (field['options'] as List<Object?>? ?? []).cast<Map<String, Object?>>())
              (value: option['value']! as String, label: option['label']! as String),
          ],
          maxLength: field['max_length'] as int?,
        ),
    ],
  );
}

/// Every answer waits for the test.
class Scripted implements Backend, DraftRepository, FormSource, CommandOutbox {
  final updates = <String, StreamController<Draft?>>{};
  final saves = <({String job, Map<String, Object?> answers, Completer<Draft> done})>[];

  void stored(String job, Object? answers) =>
      updates[job]!.add(answers == null ? null : Draft(jobId: job, answers: answers, version: 1));

  @override
  Stream<Draft?> watch(String jobId) => (updates[jobId] = StreamController()).stream;
  @override
  Future<Draft> save(String jobId, Object? answers) {
    final done = Completer<Draft>();
    saves.add((job: jobId, answers: answers! as Map<String, Object?>, done: done));
    return done.future;
  }

  void acknowledge(int index) => saves[index].done.complete(Draft(jobId: '17', answers: null, version: 1));

  @override
  Future<FormDefinition?> cached([int? operationVersion]) async => fixture(operationVersion == 1 ? 'A' : 'F');
  @override
  Future<String?> outcome(String jobId) async => null;
  @override
  DraftRepository get drafts => this;
  @override
  FormSource get forms => this;
  @override
  CommandOutbox get commands => this;
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

void main() {
  late Scripted store;
  setUp(() => store = Scripted());

  Future<void> show(WidgetTester tester, String form, {String job = '17'}) => tester.pumpWidget(
    MaterialApp(
      home: Scaffold(
        body: SingleChildScrollView(
          child: Inspection(key: ValueKey(job), jobId: job, backend: store, form: fixture(form)),
        ),
      ),
    ),
  );

  Map<String, Object?> envelope(Map<String, Object?> values, {int version = 1}) => {
    'revision': 'A',
    'operation_version': version,
    'values': values,
  };

  testWidgets('an older answer says nothing about newer text', (tester) async {
    await show(tester, 'A');
    store.stored('17', null);
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), 'one');
    await tester.enterText(find.byType(TextField), 'two');
    store.acknowledge(0);
    await tester.pumpAndSettle();
    expect(find.text('Draft, not saved yet'), findsOneWidget);
    store.saves[1].done.completeError(const StoreException('the disk is full'));
    await tester.pumpAndSettle();
    expect(find.text('Not saved: the disk is full'), findsOneWidget);
    expect(find.text('two'), findsOneWidget);

    await tester.tap(find.text('Save again'));
    await tester.enterText(find.byType(TextField), 'three');
    store.acknowledge(3);
    await tester.pumpAndSettle();
    expect(find.text('Saved on device'), findsOneWidget);
    store.saves[2].done.completeError(const StoreException('late'));
    await tester.pumpAndSettle();
    expect(find.text('Saved on device'), findsOneWidget);
  });

  testWidgets('typing before the draft arrives keeps both', (tester) async {
    await show(tester, 'A');
    await tester.enterText(find.byType(TextField), 'typed early');
    expect(store.saves, isEmpty);
    store.stored('17', envelope({'result': 'repair', 'notes': 'stored', 'gone': 1}));
    await tester.pumpAndSettle();
    expect(find.text('typed early'), findsOneWidget);
    expect(store.saves.single.answers['values'], {'result': 'repair', 'notes': 'typed early', 'gone': 1});
    expect(find.text('Draft, not saved yet'), findsOneWidget);
  });

  testWidgets('a new form keeps the focus, the selection and the answers', (tester) async {
    await show(tester, 'A');
    store.stored('17', envelope({'result': 'repair', 'notes': 'Replace belt'}));
    await tester.pumpAndSettle();
    await tester.showKeyboard(find.byType(TextField));
    tester.testTextInput.updateEditingValue(
      const TextEditingValue(text: 'Replace belt', selection: TextSelection(baseOffset: 2, extentOffset: 5)),
    );
    await show(tester, 'B');
    await tester.pumpAndSettle();
    expect(find.text('Technician notes'), findsOneWidget);
    expect(find.text('Unable to access'), findsOneWidget);
    expect(
      tester.getTopLeft(find.byType(TextField)).dy,
      lessThan(tester.getTopLeft(find.text('Needs repair')).dy),
    );
    final text = tester.widget<EditableText>(find.byType(EditableText));
    expect(text.focusNode.hasFocus, isTrue);
    expect(text.controller.selection, const TextSelection(baseOffset: 2, extentOffset: 5));
    expect(text.controller.text, 'Replace belt');
  });

  testWidgets('a new form waits until an input method is done', (tester) async {
    await show(tester, 'A');
    store.stored('17', null);
    await tester.pumpAndSettle();
    await tester.showKeyboard(find.byType(TextField));
    tester.testTextInput.updateEditingValue(
      const TextEditingValue(
        text: 'pi',
        selection: TextSelection.collapsed(offset: 2),
        composing: TextRange(start: 0, end: 2),
      ),
    );
    await show(tester, 'B');
    await tester.pump();
    expect(find.text('Technician notes'), findsNothing);
    tester.testTextInput.updateEditingValue(
      const TextEditingValue(text: '皮', selection: TextSelection.collapsed(offset: 1)),
    );
    await tester.pumpAndSettle();
    expect(find.text('Technician notes'), findsOneWidget);
    expect(find.text('皮'), findsOneWidget);
  });

  testWidgets('a required control that this app lacks blocks completion, not the draft', (tester) async {
    await show(tester, 'C');
    store.stored('17', envelope({'result': 'repair', 'notes': 'kept'}));
    await tester.pumpAndSettle();
    expect(find.textContaining('can’t show “Customer signature”'), findsOneWidget);
    for (final name in ['Check answers', 'Queue']) {
      expect(tester.widget<OutlinedButton>(find.widgetWithText(OutlinedButton, name)).enabled, isFalse);
    }
    await tester.enterText(find.byType(TextField), 'more');
    expect(store.saves.single.answers['values'], {'result': 'repair', 'notes': 'more'});
  });

  testWidgets('an option that went is kept and named, and nothing replaces it', (tester) async {
    await show(tester, 'D');
    store.stored('17', envelope({'result': 'inaccessible', 'notes': ''}));
    await tester.pumpAndSettle();
    expect(find.textContaining('“inaccessible” is no longer offered'), findsOneWidget);
    await tester.tap(find.text('Check answers'));
    await tester.pumpAndSettle();
    expect(find.text('Missing: Result'), findsOneWidget);
    expect(store.saves, isEmpty);
  });

  testWidgets('answers to an older version are shown in it, and changed by nobody', (tester) async {
    await show(tester, 'F');
    store.stored('17', envelope({'result': 'pass', 'notes': 'old'}));
    await tester.pumpAndSettle();
    expect(find.text('Pass'), findsOneWidget);
    expect(find.text('Repaired'), findsNothing);
    expect(find.textContaining('Please review them'), findsOneWidget);
    await tester.tap(find.text('Needs repair'));
    expect(store.saves, isEmpty);

    await tester.tap(find.text('Start again with the new form'));
    await tester.pumpAndSettle();
    expect(find.text('Repaired'), findsOneWidget);
    expect(store.saves.single.answers['operation_version'], 2);
    expect(store.saves.single.answers['values'], isEmpty);
    expect(store.saves.single.answers['previous'], {
      'operation_version': 1,
      'values': {'result': 'pass', 'notes': 'old'},
    });
  });

  testWidgets('a store that answers after the screen went changes nothing', (tester) async {
    await show(tester, 'A');
    store.stored('17', null);
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), 'one');
    await show(tester, 'A', job: '18');
    store.stored('18', null);
    store.acknowledge(0);
    await tester.pumpAndSettle();
    expect(store.updates['17']!.hasListener, isFalse);
    expect(find.text('Not started'), findsOneWidget);
    expect(find.text('one'), findsNothing);
  });

  testWidgets('controls have a role and a name, also with text in them', (tester) async {
    await show(tester, 'A');
    store.stored('17', envelope({'result': 'repair', 'notes': 'Replace belt'}));
    await tester.pumpAndSettle();
    final notes = tester.getSemantics(find.byType(EditableText)).getSemanticsData();
    expect((notes.label, notes.value), ('Notes', 'Replace belt'));
    final choice = tester.getSemantics(find.text('Needs repair')).getSemanticsData();
    expect(choice.flagsCollection.isChecked, CheckedState.isTrue);
    expect(find.bySemanticsLabel('Result'), findsOneWidget);
  });

  test('the limit counts code points, and never cuts a character', () {
    TextEditingValue paste(String text, {int max = 1000}) => CodePointLimit(max).formatEditUpdate(
      TextEditingValue.empty,
      TextEditingValue(
        text: text,
        selection: TextSelection.collapsed(offset: text.length),
      ),
    );
    expect(paste('x' * 1001).text.length, 1000);
    expect(paste('${'x' * 999}😀').text, '${'x' * 999}😀');
    expect(paste('${'x' * 999}😀y').text, '${'x' * 999}😀');
    // Three code points don't fit in the two that are left.
    expect(paste('${'x' * 998}👩‍🔧').text, 'x' * 998);
    expect(paste('${'x' * 999}e\u0301').text, 'x' * 999);
  });

  testWidgets('on macOS, a group has the name and the text that the engine leaves off the field', (
    tester,
  ) async {
    final semantics = tester.ensureSemantics();
    final field = fixture('A').fields.last;
    final controller = TextEditingController();
    addTearDown(controller.dispose);
    await tester.pumpWidget(
      MaterialApp(
        home: Material(
          child: NotesField(field: field, controller: controller, onChanged: (_) {}),
        ),
      ),
    );
    controller.text = 'Replace belt';
    await tester.pump();
    final group = tester.getSemantics(find.bySemanticsLabel(field.label).first).getSemanticsData();
    expect(
      (group.label, group.value, group.flagsCollection.isTextField),
      (field.label, 'Replace belt', false),
    );
    semantics.dispose();
  }, variant: TargetPlatformVariant.only(TargetPlatform.macOS));
}
