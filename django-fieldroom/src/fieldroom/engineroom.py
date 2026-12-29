"""Opt in to an Engineroom operation without importing it in the core."""

from django.core.exceptions import ValidationError

from .resources import Action, Resource


class FromEngineroom(Resource):
    """Declare model, fields, mobile scope and offline operation names explicitly.

    Set request.workspace from trusted authentication before discovery. Only
    simple forms whose cleaned values can be bound again are suitable.
    """

    offline = ()

    @classmethod
    def get_actions(cls):
        from engineroom import operation_form

        def bind(key):
            form = operation_form(cls.model, key, version=1)

            @Action(key=key, form=form, offline=True)
            def invoke(self, request, record, cleaned_data):
                from engineroom import Status, execute

                result = execute(
                    request,
                    cls.model,
                    record.pk,
                    key,
                    revision=getattr(record, cls.revision_field),
                    data=cleaned_data,
                    version=1,
                )
                if result.status != Status.OK:
                    raise ValidationError("Refresh the record.")

            return invoke

        return [bind(key) for key in cls.offline]

    def snapshot_actions(self, request, records):
        from engineroom import operations_for

        if type(self).has_action_permission is not FromEngineroom.has_action_permission:
            return super().snapshot_actions(request, records)
        available = operations_for(request, self.model, [record.pk for record in records])
        return {
            pk: [key for key in self.offline if any(op["key"] == key and op["version"] == 1 for op in ops)]
            for pk, ops in available.items()
        }

    def has_action_permission(self, request, record, action):
        from engineroom import available_operations

        return action.key in self.offline and any(
            op["key"] == action.key and op["version"] == action.version
            for op in available_operations(request, record) or ()
        )
