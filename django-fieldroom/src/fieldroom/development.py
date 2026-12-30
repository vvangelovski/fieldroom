"""Signing in while you develop, with synthetic data. It isn't a sign-in, and doesn't look like one."""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import checks
from django.db.models import CharField, IntegerField, OuterRef
from django.db.models.functions import Cast

from .models import AccountRotation
from .sites import FieldroomSite

PREFIX = "development-"


class DevelopmentSite(FieldroomSite):
    """Takes the tokens in FIELDROOM_DEVELOPMENT_TOKENS, which maps each to a username. Only with DEBUG."""

    development = True

    def authenticate(self, request):
        if not settings.DEBUG:
            return None
        scheme, _, token = request.headers.get("Authorization", "").partition(" ")
        username = get_tokens().get(token)
        if scheme.lower() != "bearer" or not token.startswith(PREFIX) or username is None:
            return None
        users = get_user_model()
        if not isinstance(users._meta.pk, IntegerField):
            return users._default_manager.filter(**{users.USERNAME_FIELD: username}).first()
        generation = AccountRotation.objects.filter(pk=Cast(OuterRef("pk"), CharField())).values("generation")[:1]
        return (
            users._default_manager.annotate(_fieldroom_generation=generation)
            .filter(**{users.USERNAME_FIELD: username})
            .first()
        )


def get_tokens():
    return getattr(settings, "FIELDROOM_DEVELOPMENT_TOKENS", {})


def check_tokens(app_configs=None, **kwargs):
    """The prefix keeps anybody from putting a real secret here, or from taking one of these for a real one."""
    return [
        # Without the token, which may be a real one.
        checks.Error(
            f"The development token of {username!r} has to start with {PREFIX!r}.",
            hint="These tokens are not a way to sign in for real.",
            id="fieldroom.E021",
        )
        for token, username in get_tokens().items()
        if not token.startswith(PREFIX)
    ]


def check_deployment(app_configs=None, **kwargs):
    from .sites import site

    if not site.development:
        return []
    return [
        checks.Error(
            "FIELDROOM_SITE is a site for development, which signs nobody in without DEBUG.",
            hint="Name a subclass of FieldroomSite whose authenticate() uses what your project has.",
            id="fieldroom.E022",
        )
    ]
