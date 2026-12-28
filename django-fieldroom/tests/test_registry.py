from django.test import SimpleTestCase
from fieldroom import Action, AlreadyRegistered, FieldroomSite, Resource, site

from .test_checks import AForm


class RegistryTests(SimpleTestCase):
    def test_an_app_s_fieldroom_module_is_found(self):
        self.assertEqual([resource.key for resource in site.resources], ["jobs"])

    def test_a_key_is_only_used_once(self):
        class One(Resource):
            key = "jobs"

        class Two(Resource):
            key = "jobs"

        mine = FieldroomSite()
        self.assertIs(mine.register(One), One)
        with self.assertRaisesMessage(AlreadyRegistered, "Two is already used by") as caught:
            mine.register(Two)
        self.assertIn("One", str(caught.exception))
        self.assertEqual(mine.resources, (One,))


class ActionTests(SimpleTestCase):
    class Base(Resource):
        @Action(key="second", form=AForm)
        def b(self, request, record, cleaned_data):
            return "base", cleaned_data

        @Action(key="third", form=AForm)
        def a(self, request, record, cleaned_data):
            pass

    def keys(self, resource):
        return [action.key for action in resource.get_actions()]

    def test_they_keep_the_order_they_were_written_in(self):
        class More(self.Base):
            @Action(key="last", form=AForm)
            def a_last(self, request, record, cleaned_data):
                pass

        self.assertEqual(self.keys(More), ["second", "third", "last"])

    def test_a_subclass_can_drop_one(self):
        class Less(self.Base):
            b = None

        self.assertEqual(self.keys(Less), ["third"])

    def test_overriding_without_the_decorator_publishes_nothing(self):
        class Plain(self.Base):
            def b(self, request, record, cleaned_data):
                pass

        self.assertEqual(self.keys(Plain), ["third"])

    def test_the_method_can_still_be_called(self):
        self.assertEqual(self.Base().b(None, None, {"x": 1}), ("base", {"x": 1}))

    def test_a_label_comes_from_the_key(self):
        self.assertEqual(Action(key="give_back", form=AForm).label, "Give back")
