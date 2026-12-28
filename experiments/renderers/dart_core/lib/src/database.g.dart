// GENERATED CODE - DO NOT MODIFY BY HAND

part of 'database.dart';

// ignore_for_file: type=lint
class $DraftTableTable extends DraftTable
    with TableInfo<$DraftTableTable, DraftTableData> {
  @override
  final GeneratedDatabase attachedDatabase;
  final String? _alias;
  $DraftTableTable(this.attachedDatabase, [this._alias]);
  static const VerificationMeta _jobIdMeta = const VerificationMeta('jobId');
  @override
  late final GeneratedColumn<String> jobId = GeneratedColumn<String>(
    'job_id',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _answersMeta = const VerificationMeta(
    'answers',
  );
  @override
  late final GeneratedColumn<String> answers = GeneratedColumn<String>(
    'answers',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _versionMeta = const VerificationMeta(
    'version',
  );
  @override
  late final GeneratedColumn<int> version = GeneratedColumn<int>(
    'version',
    aliasedName,
    false,
    type: DriftSqlType.int,
    requiredDuringInsert: true,
  );
  @override
  List<GeneratedColumn> get $columns => [jobId, answers, version];
  @override
  String get aliasedName => _alias ?? actualTableName;
  @override
  String get actualTableName => $name;
  static const String $name = 'draft';
  @override
  VerificationContext validateIntegrity(
    Insertable<DraftTableData> instance, {
    bool isInserting = false,
  }) {
    final context = VerificationContext();
    final data = instance.toColumns(true);
    if (data.containsKey('job_id')) {
      context.handle(
        _jobIdMeta,
        jobId.isAcceptableOrUnknown(data['job_id']!, _jobIdMeta),
      );
    } else if (isInserting) {
      context.missing(_jobIdMeta);
    }
    if (data.containsKey('answers')) {
      context.handle(
        _answersMeta,
        answers.isAcceptableOrUnknown(data['answers']!, _answersMeta),
      );
    } else if (isInserting) {
      context.missing(_answersMeta);
    }
    if (data.containsKey('version')) {
      context.handle(
        _versionMeta,
        version.isAcceptableOrUnknown(data['version']!, _versionMeta),
      );
    } else if (isInserting) {
      context.missing(_versionMeta);
    }
    return context;
  }

  @override
  Set<GeneratedColumn> get $primaryKey => {jobId};
  @override
  DraftTableData map(Map<String, dynamic> data, {String? tablePrefix}) {
    final effectivePrefix = tablePrefix != null ? '$tablePrefix.' : '';
    return DraftTableData(
      jobId: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}job_id'],
      )!,
      answers: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}answers'],
      )!,
      version: attachedDatabase.typeMapping.read(
        DriftSqlType.int,
        data['${effectivePrefix}version'],
      )!,
    );
  }

  @override
  $DraftTableTable createAlias(String alias) {
    return $DraftTableTable(attachedDatabase, alias);
  }

  @override
  bool get isStrict => true;
}

class DraftTableData extends DataClass implements Insertable<DraftTableData> {
  final String jobId;
  final String answers;
  final int version;
  const DraftTableData({
    required this.jobId,
    required this.answers,
    required this.version,
  });
  @override
  Map<String, Expression> toColumns(bool nullToAbsent) {
    final map = <String, Expression>{};
    map['job_id'] = Variable<String>(jobId);
    map['answers'] = Variable<String>(answers);
    map['version'] = Variable<int>(version);
    return map;
  }

  DraftTableCompanion toCompanion(bool nullToAbsent) {
    return DraftTableCompanion(
      jobId: Value(jobId),
      answers: Value(answers),
      version: Value(version),
    );
  }

  factory DraftTableData.fromJson(
    Map<String, dynamic> json, {
    ValueSerializer? serializer,
  }) {
    serializer ??= driftRuntimeOptions.defaultSerializer;
    return DraftTableData(
      jobId: serializer.fromJson<String>(json['jobId']),
      answers: serializer.fromJson<String>(json['answers']),
      version: serializer.fromJson<int>(json['version']),
    );
  }
  @override
  Map<String, dynamic> toJson({ValueSerializer? serializer}) {
    serializer ??= driftRuntimeOptions.defaultSerializer;
    return <String, dynamic>{
      'jobId': serializer.toJson<String>(jobId),
      'answers': serializer.toJson<String>(answers),
      'version': serializer.toJson<int>(version),
    };
  }

  DraftTableData copyWith({String? jobId, String? answers, int? version}) =>
      DraftTableData(
        jobId: jobId ?? this.jobId,
        answers: answers ?? this.answers,
        version: version ?? this.version,
      );
  DraftTableData copyWithCompanion(DraftTableCompanion data) {
    return DraftTableData(
      jobId: data.jobId.present ? data.jobId.value : this.jobId,
      answers: data.answers.present ? data.answers.value : this.answers,
      version: data.version.present ? data.version.value : this.version,
    );
  }

  @override
  String toString() {
    return (StringBuffer('DraftTableData(')
          ..write('jobId: $jobId, ')
          ..write('answers: $answers, ')
          ..write('version: $version')
          ..write(')'))
        .toString();
  }

  @override
  int get hashCode => Object.hash(jobId, answers, version);
  @override
  bool operator ==(Object other) =>
      identical(this, other) ||
      (other is DraftTableData &&
          other.jobId == this.jobId &&
          other.answers == this.answers &&
          other.version == this.version);
}

class DraftTableCompanion extends UpdateCompanion<DraftTableData> {
  final Value<String> jobId;
  final Value<String> answers;
  final Value<int> version;
  final Value<int> rowid;
  const DraftTableCompanion({
    this.jobId = const Value.absent(),
    this.answers = const Value.absent(),
    this.version = const Value.absent(),
    this.rowid = const Value.absent(),
  });
  DraftTableCompanion.insert({
    required String jobId,
    required String answers,
    required int version,
    this.rowid = const Value.absent(),
  }) : jobId = Value(jobId),
       answers = Value(answers),
       version = Value(version);
  static Insertable<DraftTableData> custom({
    Expression<String>? jobId,
    Expression<String>? answers,
    Expression<int>? version,
    Expression<int>? rowid,
  }) {
    return RawValuesInsertable({
      if (jobId != null) 'job_id': jobId,
      if (answers != null) 'answers': answers,
      if (version != null) 'version': version,
      if (rowid != null) 'rowid': rowid,
    });
  }

  DraftTableCompanion copyWith({
    Value<String>? jobId,
    Value<String>? answers,
    Value<int>? version,
    Value<int>? rowid,
  }) {
    return DraftTableCompanion(
      jobId: jobId ?? this.jobId,
      answers: answers ?? this.answers,
      version: version ?? this.version,
      rowid: rowid ?? this.rowid,
    );
  }

  @override
  Map<String, Expression> toColumns(bool nullToAbsent) {
    final map = <String, Expression>{};
    if (jobId.present) {
      map['job_id'] = Variable<String>(jobId.value);
    }
    if (answers.present) {
      map['answers'] = Variable<String>(answers.value);
    }
    if (version.present) {
      map['version'] = Variable<int>(version.value);
    }
    if (rowid.present) {
      map['rowid'] = Variable<int>(rowid.value);
    }
    return map;
  }

  @override
  String toString() {
    return (StringBuffer('DraftTableCompanion(')
          ..write('jobId: $jobId, ')
          ..write('answers: $answers, ')
          ..write('version: $version, ')
          ..write('rowid: $rowid')
          ..write(')'))
        .toString();
  }
}

abstract class _$DraftDatabase extends GeneratedDatabase {
  _$DraftDatabase(QueryExecutor e) : super(e);
  $DraftDatabaseManager get managers => $DraftDatabaseManager(this);
  late final $DraftTableTable draftTable = $DraftTableTable(this);
  @override
  Iterable<TableInfo<Table, Object?>> get allTables =>
      allSchemaEntities.whereType<TableInfo<Table, Object?>>();
  @override
  List<DatabaseSchemaEntity> get allSchemaEntities => [draftTable];
}

typedef $$DraftTableTableCreateCompanionBuilder = DraftTableCompanion Function({
  required String jobId,
  required String answers,
  required int version,
  Value<int> rowid,
});
typedef $$DraftTableTableUpdateCompanionBuilder = DraftTableCompanion Function({
  Value<String> jobId,
  Value<String> answers,
  Value<int> version,
  Value<int> rowid,
});

class $$DraftTableTableFilterComposer
    extends Composer<_$DraftDatabase, $DraftTableTable> {
  $$DraftTableTableFilterComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  ColumnFilters<String> get jobId => $composableBuilder(
    column: $table.jobId,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get answers => $composableBuilder(
    column: $table.answers,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<int> get version => $composableBuilder(
    column: $table.version,
    builder: (column) => ColumnFilters(column),
  );
}

class $$DraftTableTableOrderingComposer
    extends Composer<_$DraftDatabase, $DraftTableTable> {
  $$DraftTableTableOrderingComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  ColumnOrderings<String> get jobId => $composableBuilder(
    column: $table.jobId,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get answers => $composableBuilder(
    column: $table.answers,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<int> get version => $composableBuilder(
    column: $table.version,
    builder: (column) => ColumnOrderings(column),
  );
}

class $$DraftTableTableAnnotationComposer
    extends Composer<_$DraftDatabase, $DraftTableTable> {
  $$DraftTableTableAnnotationComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  GeneratedColumn<String> get jobId =>
      $composableBuilder(column: $table.jobId, builder: (column) => column);

  GeneratedColumn<String> get answers =>
      $composableBuilder(column: $table.answers, builder: (column) => column);

  GeneratedColumn<int> get version =>
      $composableBuilder(column: $table.version, builder: (column) => column);
}

class $$DraftTableTableTableManager
    extends
        RootTableManager<
          _$DraftDatabase,
          $DraftTableTable,
          DraftTableData,
          $$DraftTableTableFilterComposer,
          $$DraftTableTableOrderingComposer,
          $$DraftTableTableAnnotationComposer,
          $$DraftTableTableCreateCompanionBuilder,
          $$DraftTableTableUpdateCompanionBuilder,
          (
            DraftTableData,
            BaseReferences<_$DraftDatabase, $DraftTableTable, DraftTableData>,
          ),
          DraftTableData,
          PrefetchHooks Function()
        > {
  $$DraftTableTableTableManager(_$DraftDatabase db, $DraftTableTable table)
    : super(
        TableManagerState(
          db: db,
          table: table,
          createFilteringComposer: () =>
              $$DraftTableTableFilterComposer($db: db, $table: table),
          createOrderingComposer: () =>
              $$DraftTableTableOrderingComposer($db: db, $table: table),
          createComputedFieldComposer: () =>
              $$DraftTableTableAnnotationComposer($db: db, $table: table),
          updateCompanionCallback:
              ({
                Value<String> jobId = const Value.absent(),
                Value<String> answers = const Value.absent(),
                Value<int> version = const Value.absent(),
                Value<int> rowid = const Value.absent(),
              }) => DraftTableCompanion(
                jobId: jobId,
                answers: answers,
                version: version,
                rowid: rowid,
              ),
          createCompanionCallback:
              ({
                required String jobId,
                required String answers,
                required int version,
                Value<int> rowid = const Value.absent(),
              }) => DraftTableCompanion.insert(
                jobId: jobId,
                answers: answers,
                version: version,
                rowid: rowid,
              ),
          withReferenceMapper: (p0) => p0
              .map(
                (e) => (
                  e.readTable<$DraftTableTable, DraftTableData>(table),
                  BaseReferences<
                    _$DraftDatabase,
                    $DraftTableTable,
                    DraftTableData
                  >(db, table, e),
                ),
              )
              .toList(),
          prefetchHooksCallback: null,
        ),
      );
}

typedef $$DraftTableTableProcessedTableManager =
    ProcessedTableManager<
      _$DraftDatabase,
      $DraftTableTable,
      DraftTableData,
      $$DraftTableTableFilterComposer,
      $$DraftTableTableOrderingComposer,
      $$DraftTableTableAnnotationComposer,
      $$DraftTableTableCreateCompanionBuilder,
      $$DraftTableTableUpdateCompanionBuilder,
      (
        DraftTableData,
        BaseReferences<_$DraftDatabase, $DraftTableTable, DraftTableData>,
      ),
      DraftTableData,
      PrefetchHooks Function()
    >;

class $DraftDatabaseManager {
  final _$DraftDatabase _db;
  $DraftDatabaseManager(this._db);
  $$DraftTableTableTableManager get draftTable =>
      $$DraftTableTableTableManager(_db, _db.draftTable);
}

class $CommandTableTable extends CommandTable
    with TableInfo<$CommandTableTable, CommandTableData> {
  @override
  final GeneratedDatabase attachedDatabase;
  final String? _alias;
  $CommandTableTable(this.attachedDatabase, [this._alias]);
  static const VerificationMeta _positionMeta = const VerificationMeta(
    'position',
  );
  @override
  late final GeneratedColumn<int> position = GeneratedColumn<int>(
    'position',
    aliasedName,
    true,
    type: DriftSqlType.int,
    requiredDuringInsert: false,
  );
  static const VerificationMeta _idMeta = const VerificationMeta('id');
  @override
  late final GeneratedColumn<String> id = GeneratedColumn<String>(
    'id',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
    defaultConstraints: GeneratedColumn.constraintIsAlways('UNIQUE'),
  );
  static const VerificationMeta _accountMeta = const VerificationMeta(
    'account',
  );
  @override
  late final GeneratedColumn<String> account = GeneratedColumn<String>(
    'account',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _bodyMeta = const VerificationMeta('body');
  @override
  late final GeneratedColumn<String> body = GeneratedColumn<String>(
    'body',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _outcomeMeta = const VerificationMeta(
    'outcome',
  );
  @override
  late final GeneratedColumn<String> outcome = GeneratedColumn<String>(
    'outcome',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  @override
  List<GeneratedColumn> get $columns => [position, id, account, body, outcome];
  @override
  String get aliasedName => _alias ?? actualTableName;
  @override
  String get actualTableName => $name;
  static const String $name = 'command';
  @override
  VerificationContext validateIntegrity(
    Insertable<CommandTableData> instance, {
    bool isInserting = false,
  }) {
    final context = VerificationContext();
    final data = instance.toColumns(true);
    if (data.containsKey('position')) {
      context.handle(
        _positionMeta,
        position.isAcceptableOrUnknown(data['position']!, _positionMeta),
      );
    }
    if (data.containsKey('id')) {
      context.handle(_idMeta, id.isAcceptableOrUnknown(data['id']!, _idMeta));
    } else if (isInserting) {
      context.missing(_idMeta);
    }
    if (data.containsKey('account')) {
      context.handle(
        _accountMeta,
        account.isAcceptableOrUnknown(data['account']!, _accountMeta),
      );
    } else if (isInserting) {
      context.missing(_accountMeta);
    }
    if (data.containsKey('body')) {
      context.handle(
        _bodyMeta,
        body.isAcceptableOrUnknown(data['body']!, _bodyMeta),
      );
    } else if (isInserting) {
      context.missing(_bodyMeta);
    }
    if (data.containsKey('outcome')) {
      context.handle(
        _outcomeMeta,
        outcome.isAcceptableOrUnknown(data['outcome']!, _outcomeMeta),
      );
    } else if (isInserting) {
      context.missing(_outcomeMeta);
    }
    return context;
  }

  @override
  Set<GeneratedColumn> get $primaryKey => {position};
  @override
  CommandTableData map(Map<String, dynamic> data, {String? tablePrefix}) {
    final effectivePrefix = tablePrefix != null ? '$tablePrefix.' : '';
    return CommandTableData(
      position: attachedDatabase.typeMapping.read(
        DriftSqlType.int,
        data['${effectivePrefix}position'],
      ),
      id: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}id'],
      )!,
      account: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}account'],
      )!,
      body: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}body'],
      )!,
      outcome: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}outcome'],
      )!,
    );
  }

  @override
  $CommandTableTable createAlias(String alias) {
    return $CommandTableTable(attachedDatabase, alias);
  }

  @override
  bool get isStrict => true;
}

class CommandTableData extends DataClass
    implements Insertable<CommandTableData> {
  final int? position;
  final String id;
  final String account;
  final String body;
  final String outcome;
  const CommandTableData({
    this.position,
    required this.id,
    required this.account,
    required this.body,
    required this.outcome,
  });
  @override
  Map<String, Expression> toColumns(bool nullToAbsent) {
    final map = <String, Expression>{};
    if (!nullToAbsent || position != null) {
      map['position'] = Variable<int>(position);
    }
    map['id'] = Variable<String>(id);
    map['account'] = Variable<String>(account);
    map['body'] = Variable<String>(body);
    map['outcome'] = Variable<String>(outcome);
    return map;
  }

  CommandTableCompanion toCompanion(bool nullToAbsent) {
    return CommandTableCompanion(
      position: position == null && nullToAbsent
          ? const Value.absent()
          : Value(position),
      id: Value(id),
      account: Value(account),
      body: Value(body),
      outcome: Value(outcome),
    );
  }

  factory CommandTableData.fromJson(
    Map<String, dynamic> json, {
    ValueSerializer? serializer,
  }) {
    serializer ??= driftRuntimeOptions.defaultSerializer;
    return CommandTableData(
      position: serializer.fromJson<int?>(json['position']),
      id: serializer.fromJson<String>(json['id']),
      account: serializer.fromJson<String>(json['account']),
      body: serializer.fromJson<String>(json['body']),
      outcome: serializer.fromJson<String>(json['outcome']),
    );
  }
  @override
  Map<String, dynamic> toJson({ValueSerializer? serializer}) {
    serializer ??= driftRuntimeOptions.defaultSerializer;
    return <String, dynamic>{
      'position': serializer.toJson<int?>(position),
      'id': serializer.toJson<String>(id),
      'account': serializer.toJson<String>(account),
      'body': serializer.toJson<String>(body),
      'outcome': serializer.toJson<String>(outcome),
    };
  }

  CommandTableData copyWith({
    Value<int?> position = const Value.absent(),
    String? id,
    String? account,
    String? body,
    String? outcome,
  }) => CommandTableData(
    position: position.present ? position.value : this.position,
    id: id ?? this.id,
    account: account ?? this.account,
    body: body ?? this.body,
    outcome: outcome ?? this.outcome,
  );
  CommandTableData copyWithCompanion(CommandTableCompanion data) {
    return CommandTableData(
      position: data.position.present ? data.position.value : this.position,
      id: data.id.present ? data.id.value : this.id,
      account: data.account.present ? data.account.value : this.account,
      body: data.body.present ? data.body.value : this.body,
      outcome: data.outcome.present ? data.outcome.value : this.outcome,
    );
  }

  @override
  String toString() {
    return (StringBuffer('CommandTableData(')
          ..write('position: $position, ')
          ..write('id: $id, ')
          ..write('account: $account, ')
          ..write('body: $body, ')
          ..write('outcome: $outcome')
          ..write(')'))
        .toString();
  }

  @override
  int get hashCode => Object.hash(position, id, account, body, outcome);
  @override
  bool operator ==(Object other) =>
      identical(this, other) ||
      (other is CommandTableData &&
          other.position == this.position &&
          other.id == this.id &&
          other.account == this.account &&
          other.body == this.body &&
          other.outcome == this.outcome);
}

class CommandTableCompanion extends UpdateCompanion<CommandTableData> {
  final Value<int?> position;
  final Value<String> id;
  final Value<String> account;
  final Value<String> body;
  final Value<String> outcome;
  const CommandTableCompanion({
    this.position = const Value.absent(),
    this.id = const Value.absent(),
    this.account = const Value.absent(),
    this.body = const Value.absent(),
    this.outcome = const Value.absent(),
  });
  CommandTableCompanion.insert({
    this.position = const Value.absent(),
    required String id,
    required String account,
    required String body,
    required String outcome,
  }) : id = Value(id),
       account = Value(account),
       body = Value(body),
       outcome = Value(outcome);
  static Insertable<CommandTableData> custom({
    Expression<int>? position,
    Expression<String>? id,
    Expression<String>? account,
    Expression<String>? body,
    Expression<String>? outcome,
  }) {
    return RawValuesInsertable({
      if (position != null) 'position': position,
      if (id != null) 'id': id,
      if (account != null) 'account': account,
      if (body != null) 'body': body,
      if (outcome != null) 'outcome': outcome,
    });
  }

  CommandTableCompanion copyWith({
    Value<int?>? position,
    Value<String>? id,
    Value<String>? account,
    Value<String>? body,
    Value<String>? outcome,
  }) {
    return CommandTableCompanion(
      position: position ?? this.position,
      id: id ?? this.id,
      account: account ?? this.account,
      body: body ?? this.body,
      outcome: outcome ?? this.outcome,
    );
  }

  @override
  Map<String, Expression> toColumns(bool nullToAbsent) {
    final map = <String, Expression>{};
    if (position.present) {
      map['position'] = Variable<int>(position.value);
    }
    if (id.present) {
      map['id'] = Variable<String>(id.value);
    }
    if (account.present) {
      map['account'] = Variable<String>(account.value);
    }
    if (body.present) {
      map['body'] = Variable<String>(body.value);
    }
    if (outcome.present) {
      map['outcome'] = Variable<String>(outcome.value);
    }
    return map;
  }

  @override
  String toString() {
    return (StringBuffer('CommandTableCompanion(')
          ..write('position: $position, ')
          ..write('id: $id, ')
          ..write('account: $account, ')
          ..write('body: $body, ')
          ..write('outcome: $outcome')
          ..write(')'))
        .toString();
  }
}

abstract class _$CommandDatabase extends GeneratedDatabase {
  _$CommandDatabase(QueryExecutor e) : super(e);
  $CommandDatabaseManager get managers => $CommandDatabaseManager(this);
  late final $CommandTableTable commandTable = $CommandTableTable(this);
  @override
  Iterable<TableInfo<Table, Object?>> get allTables =>
      allSchemaEntities.whereType<TableInfo<Table, Object?>>();
  @override
  List<DatabaseSchemaEntity> get allSchemaEntities => [commandTable];
}

typedef $$CommandTableTableCreateCompanionBuilder =
    CommandTableCompanion Function({
      Value<int?> position,
      required String id,
      required String account,
      required String body,
      required String outcome,
    });
typedef $$CommandTableTableUpdateCompanionBuilder =
    CommandTableCompanion Function({
      Value<int?> position,
      Value<String> id,
      Value<String> account,
      Value<String> body,
      Value<String> outcome,
    });

class $$CommandTableTableFilterComposer
    extends Composer<_$CommandDatabase, $CommandTableTable> {
  $$CommandTableTableFilterComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  ColumnFilters<int> get position => $composableBuilder(
    column: $table.position,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get id => $composableBuilder(
    column: $table.id,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get account => $composableBuilder(
    column: $table.account,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get body => $composableBuilder(
    column: $table.body,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get outcome => $composableBuilder(
    column: $table.outcome,
    builder: (column) => ColumnFilters(column),
  );
}

class $$CommandTableTableOrderingComposer
    extends Composer<_$CommandDatabase, $CommandTableTable> {
  $$CommandTableTableOrderingComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  ColumnOrderings<int> get position => $composableBuilder(
    column: $table.position,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get id => $composableBuilder(
    column: $table.id,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get account => $composableBuilder(
    column: $table.account,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get body => $composableBuilder(
    column: $table.body,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get outcome => $composableBuilder(
    column: $table.outcome,
    builder: (column) => ColumnOrderings(column),
  );
}

class $$CommandTableTableAnnotationComposer
    extends Composer<_$CommandDatabase, $CommandTableTable> {
  $$CommandTableTableAnnotationComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  GeneratedColumn<int> get position =>
      $composableBuilder(column: $table.position, builder: (column) => column);

  GeneratedColumn<String> get id =>
      $composableBuilder(column: $table.id, builder: (column) => column);

  GeneratedColumn<String> get account =>
      $composableBuilder(column: $table.account, builder: (column) => column);

  GeneratedColumn<String> get body =>
      $composableBuilder(column: $table.body, builder: (column) => column);

  GeneratedColumn<String> get outcome =>
      $composableBuilder(column: $table.outcome, builder: (column) => column);
}

class $$CommandTableTableTableManager
    extends
        RootTableManager<
          _$CommandDatabase,
          $CommandTableTable,
          CommandTableData,
          $$CommandTableTableFilterComposer,
          $$CommandTableTableOrderingComposer,
          $$CommandTableTableAnnotationComposer,
          $$CommandTableTableCreateCompanionBuilder,
          $$CommandTableTableUpdateCompanionBuilder,
          (
            CommandTableData,
            BaseReferences<
              _$CommandDatabase,
              $CommandTableTable,
              CommandTableData
            >,
          ),
          CommandTableData,
          PrefetchHooks Function()
        > {
  $$CommandTableTableTableManager(
    _$CommandDatabase db,
    $CommandTableTable table,
  ) : super(
        TableManagerState(
          db: db,
          table: table,
          createFilteringComposer: () =>
              $$CommandTableTableFilterComposer($db: db, $table: table),
          createOrderingComposer: () =>
              $$CommandTableTableOrderingComposer($db: db, $table: table),
          createComputedFieldComposer: () =>
              $$CommandTableTableAnnotationComposer($db: db, $table: table),
          updateCompanionCallback:
              ({
                Value<int?> position = const Value.absent(),
                Value<String> id = const Value.absent(),
                Value<String> account = const Value.absent(),
                Value<String> body = const Value.absent(),
                Value<String> outcome = const Value.absent(),
              }) => CommandTableCompanion(
                position: position,
                id: id,
                account: account,
                body: body,
                outcome: outcome,
              ),
          createCompanionCallback:
              ({
                Value<int?> position = const Value.absent(),
                required String id,
                required String account,
                required String body,
                required String outcome,
              }) => CommandTableCompanion.insert(
                position: position,
                id: id,
                account: account,
                body: body,
                outcome: outcome,
              ),
          withReferenceMapper: (p0) => p0
              .map(
                (e) => (
                  e.readTable<$CommandTableTable, CommandTableData>(table),
                  BaseReferences<
                    _$CommandDatabase,
                    $CommandTableTable,
                    CommandTableData
                  >(db, table, e),
                ),
              )
              .toList(),
          prefetchHooksCallback: null,
        ),
      );
}

typedef $$CommandTableTableProcessedTableManager =
    ProcessedTableManager<
      _$CommandDatabase,
      $CommandTableTable,
      CommandTableData,
      $$CommandTableTableFilterComposer,
      $$CommandTableTableOrderingComposer,
      $$CommandTableTableAnnotationComposer,
      $$CommandTableTableCreateCompanionBuilder,
      $$CommandTableTableUpdateCompanionBuilder,
      (
        CommandTableData,
        BaseReferences<_$CommandDatabase, $CommandTableTable, CommandTableData>,
      ),
      CommandTableData,
      PrefetchHooks Function()
    >;

class $CommandDatabaseManager {
  final _$CommandDatabase _db;
  $CommandDatabaseManager(this._db);
  $$CommandTableTableTableManager get commandTable =>
      $$CommandTableTableTableManager(_db, _db.commandTable);
}
