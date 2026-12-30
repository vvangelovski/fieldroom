from django import forms
from django.core import checks
from django.test import SimpleTestCase
from fieldroom import Action, PhotosField, Resource
from fieldroom.checks import check_resource
from jobs.models import Inspection, WorkOrder


class AForm(forms.Form):
    notes = forms.CharField()


class Good(Resource):
    key = "jobs"
    model = WorkOrder
    fields = ("asset_label", "due_at", "status")

    def get_queryset(self, request):
        return WorkOrder.objects.none()


class Signature(forms.Widget):
    """A widget of the project's own."""


def ids(**changes):
    return [problem.id for problem in check_resource(type("Changed", (Good,), changes))]


def with_form_field(field):
    form = type("OneField", (forms.Form,), {"one": field})
    return ids(act=Action(key="act", form=form)(lambda *args: None))


class ResourceChecks(SimpleTestCase):
    def test_the_example_project_passes(self):
        self.assertEqual(checks.run_checks(), [])

    def test_a_good_one_passes(self):
        self.assertEqual(ids(), [])

    def test_keys(self):
        for key in (None, "", "My jobs", "jobs/1", "1jobs", "jobs\n", "x" * 51):
            with self.subTest(key=key):
                self.assertEqual(ids(key=key), ["fieldroom.E001"])

    def test_the_scope_has_no_default(self):
        self.assertEqual(ids(get_queryset=Resource.get_queryset), ["fieldroom.E002"])

    def test_a_model_is_needed(self):
        self.assertEqual(ids(model=None), ["fieldroom.E003"])

    def test_a_revision_is_needed(self):
        self.assertEqual(ids(revision_field="technician"), ["fieldroom.E004"])
        self.assertEqual(ids(model=Inspection, fields=("notes",)), ["fieldroom.E004", "fieldroom.E021"])

    def test_fields(self):
        for fields, expected in (
            ("asset_label", "E005"),
            (("asset_label", "asset_label"), "E005"),
            (("nothing",), "E006"),
            (("inspections",), "E006"),  # The other side of a foreign key.
            (("id",), "E007"),
            (("revision",), "E007"),
            (("technician",), "E008"),
        ):
            with self.subTest(fields=fields):
                self.assertEqual(ids(fields=fields), [f"fieldroom.{expected}"])

    def test_a_list_can_only_show_what_s_sent(self):
        self.assertEqual(ids(list_display=("status", "dispatcher_notes")), ["fieldroom.E009"])
        self.assertEqual(ids(list_display="status"), ["fieldroom.E005"])


class ActionChecks(SimpleTestCase):
    def test_keys(self):
        def handler(*args):
            pass

        self.assertEqual(ids(act=Action(key="Act!", form=AForm)(handler)), ["fieldroom.E010"])
        one, two = (Action(key="act", form=AForm)(handler) for _ in range(2))
        self.assertEqual(ids(one=one, two=two), ["fieldroom.E011"])

    def test_an_action_without_a_method(self):
        self.assertEqual(ids(act=Action(key="act", form=AForm)), ["fieldroom.E012"])

    def test_versions(self):
        for version in (0, "1", True):
            with self.subTest(version=version):
                action = Action(key="act", form=AForm, version=version)(lambda *args: None)
                self.assertEqual(ids(act=action), ["fieldroom.E013"])

    def test_forms(self):
        a_model_form = forms.modelform_factory(Inspection, fields=["notes"])
        for form in (None, AForm(), a_model_form):
            with self.subTest(form=form):
                action = Action(key="act", form=form)(lambda *args: None)
                self.assertEqual(ids(act=action), ["fieldroom.E014"])

    def test_fields_that_apps_can_ask_for(self):
        for field in (
            forms.CharField(),
            forms.CharField(widget=forms.Textarea),
            forms.EmailField(),
            forms.ChoiceField(choices=[("a", "A")], widget=forms.RadioSelect),
            forms.TypedChoiceField(coerce=int),
            forms.BooleanField(),
            forms.DateField(),
            PhotosField(),
        ):
            with self.subTest(field=field):
                self.assertEqual(with_form_field(field), [])

    def test_fields_that_apps_can_t_ask_for(self):
        for make in (
            forms.FileField,
            forms.DateTimeField,
            forms.JSONField,
            forms.MultipleChoiceField,
            forms.NullBooleanField,
            lambda **options: forms.ModelChoiceField(WorkOrder.objects.all(), **options),
            lambda **options: forms.CharField(widget=Signature, **options),
            lambda **options: forms.CharField(widget=forms.HiddenInput, **options),
            lambda **options: forms.CharField(widget=forms.PasswordInput, **options),
        ):
            with self.subTest(field=make):
                self.assertEqual(with_form_field(make(required=True)), ["fieldroom.E015"])
                self.assertEqual(with_form_field(make(required=False)), ["fieldroom.W001"])
