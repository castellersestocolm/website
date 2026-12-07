import os
import re
import unicodedata
from functools import cached_property
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import JSONField, Q
from django.db.models.functions import Trunc
from django.db.models.signals import pre_delete
from django.dispatch import receiver
from django.utils import timezone, translation
from django.utils.translation import gettext_lazy as _
from djmoney.models.fields import MoneyField
from versatileimagefield.fields import VersatileImageField

import comunicat.utils.crypto
from activity.enums import ProgramType
from comunicat.consts import GOOGLE_ENABLED_BY_MODULE, LOCALE_BY_MODULE
from comunicat.db.mixins import StandardModel, Timestamps
from comunicat.enums import Module
from comunicat.utils.models import language_field_default
from event.consts import EVENT_QUESTION_TYPE_FIELDS
from event.enums import (
    EventQuestionType,
    EventReminderStatus,
    EventRequirementType,
    EventStatus,
    EventType,
    RegistrationStatus,
    TransportMode,
)
from event.managers import (
    AgendaItemQuerySet,
    EventQuerySet,
    EventSeriesQuerySet,
    EventSignupQuerySet,
    RegistrationQuerySet,
)
from event.utils.event import get_event_title
from notify.enums import EmailTemplateType


# TODO: Split address into fields, add coordinates
class Location(StandardModel, Timestamps):
    name = models.CharField(max_length=255)
    address = models.CharField(max_length=255)
    description = JSONField(default=language_field_default)
    coordinate_lat = models.FloatField()
    coordinate_lon = models.FloatField()

    def __str__(self) -> str:
        return self.name


class Connection(StandardModel, Timestamps):
    name = models.CharField(max_length=255)
    type = models.PositiveSmallIntegerField(
        choices=((et.value, et.name) for et in TransportMode),
    )
    coordinate_lat = models.FloatField()
    coordinate_lon = models.FloatField()
    path = ArrayField(
        base_field=ArrayField(base_field=models.FloatField(), default=list),
        default=list,
    )
    location = models.ForeignKey(
        Location,
        null=True,
        blank=True,
        related_name="connections",
        on_delete=models.CASCADE,
    )


class EventSeries(StandardModel, Timestamps):
    title = JSONField(default=language_field_default)
    description = JSONField(default=language_field_default)

    event_title = JSONField(default=language_field_default)

    code = models.CharField(max_length=255)

    type = models.PositiveSmallIntegerField(
        choices=((et.value, et.name) for et in EventType),
        default=EventType.GENERAL,
    )
    module = models.PositiveSmallIntegerField(
        choices=((m.value, m.name) for m in Module),
        null=True,
        blank=True,
    )

    theme = models.ForeignKey(
        "theme.Theme",
        null=True,
        blank=True,
        related_name="event_series",
        on_delete=models.SET_NULL,
    )

    objects = EventSeriesQuerySet.as_manager()

    @cached_property
    def title_locale(self) -> str:
        return (
            self.title.get(translation.get_language()) or list(self.title.values())[0]
        )

    @cached_property
    def description_locale(self) -> str:
        return (
            self.description.get(translation.get_language())
            or list(self.description.values())[0]
        )

    def __str__(self) -> str:
        return self.title_locale

    class Meta:
        verbose_name = _("event series")
        verbose_name_plural = _("event series")


def get_event_poster_name(instance, filename):
    return os.path.join(
        "event/event/poster/", f"{instance.id}.{filename.split('.')[-1]}"
    )


def get_event_picture_name(instance, filename):
    return os.path.join(
        "event/event/picture/", f"{instance.id}.{filename.split('.')[-1]}"
    )


class EventSeriesModule(StandardModel, Timestamps):
    series = models.ForeignKey(
        EventSeries, related_name="modules", on_delete=models.PROTECT
    )
    # This is the module where the event is offered for registration, not who can register based on membership
    module = models.PositiveSmallIntegerField(
        choices=((m.value, m.name) for m in Module),
    )
    team = models.ForeignKey(
        "legal.Team",
        related_name="event_series_modules",
        blank=True,
        null=True,
        on_delete=models.CASCADE,
    )

    require_signup = models.BooleanField(default=True)
    require_approve = models.BooleanField(default=False)
    require_user = models.BooleanField(default=True)

    def clean(self):
        if self.team and self.module != self.team.group.module:
            raise ValidationError({"size": _("Team's module must match module.")})

    class Meta:
        unique_together = ("series", "module", "team")


class EventSeriesPrice(StandardModel, Timestamps):
    series = models.ForeignKey(
        EventSeries, related_name="prices", on_delete=models.PROTECT
    )

    module = models.PositiveSmallIntegerField(
        choices=((m.value, m.name) for m in Module),
        null=True,
        blank=True,
    )

    age_from = models.PositiveSmallIntegerField(blank=True, null=True)
    age_to = models.PositiveSmallIntegerField(blank=True, null=True)

    min_registrations = models.PositiveSmallIntegerField(default=0)

    amount = MoneyField(
        max_digits=7, decimal_places=2, null=True, blank=True, default_currency="SEK"
    )

    def __str__(self) -> str:
        if self.module:
            return f"{Module(self.module).name} - {self.series} - {self.amount}"

        return f"{self.series} - {self.amount}"

    class Meta:
        unique_together = ("series", "module", "age_from", "age_to")


class EventSeriesSignup(StandardModel, Timestamps):
    series = models.ForeignKey(
        EventSeries, related_name="signups", on_delete=models.PROTECT
    )

    module = models.PositiveSmallIntegerField(
        choices=((m.value, m.name) for m in Module),
        null=True,
        blank=True,
    )

    days_before_from = models.PositiveSmallIntegerField(blank=True, null=True)
    days_before_to = models.PositiveSmallIntegerField(blank=True, null=True)

    max_registrations = models.PositiveSmallIntegerField(null=True, blank=True)

    objects = EventSignupQuerySet.as_manager()

    def __str__(self) -> str:
        if self.module:
            return f"{Module(self.module).name} - {self.series}"

        return str(self.series)

    class Meta:
        unique_together = ("series", "module")


class EventSeriesReminder(StandardModel, Timestamps):
    series = models.ForeignKey(
        EventSeries, related_name="reminders", on_delete=models.PROTECT
    )

    module = models.PositiveSmallIntegerField(
        choices=((m.value, m.name) for m in Module),
        null=True,
        blank=True,
    )

    newsletter = models.ForeignKey(
        "notify.Newsletter",
        blank=True,
        null=True,
        related_name="event_series_reminders",
        on_delete=models.CASCADE,
    )

    template = models.ForeignKey(
        "notify.EmailTemplate",
        related_name="event_series_reminders",
        on_delete=models.CASCADE,
    )

    days_before = models.PositiveSmallIntegerField(blank=True, null=True)

    def __str__(self) -> str:
        if self.module:
            return f"{Module(self.module).name} - {self.series}"

        return str(self.series)

    def clean(self):
        validation_errors = {}
        if self.template.type != EmailTemplateType.EVENT_REMINDER:
            validation_errors["template"] = _(
                "The email template type must be EVENT_REMINDER."
            )
        if self.module:
            if self.template.module != self.module:
                validation_errors["template"] = _(
                    "The email template module must match the event series reminder module."
                )
        elif self.template.module != self.series.module:
            validation_errors["template"] = _(
                "The email template module must match the event series module."
            )

        if validation_errors:
            raise ValidationError(validation_errors)

    class Meta:
        unique_together = ("series", "module", "newsletter")


# TODO: Add event status
class Event(StandardModel, Timestamps):
    title = JSONField(default=language_field_default)

    code = models.CharField(max_length=255, blank=True)

    time_from = models.DateTimeField()
    time_to = models.DateTimeField()

    location = models.ForeignKey(
        Location, null=True, blank=True, related_name="events", on_delete=models.CASCADE
    )

    description = JSONField(default=language_field_default)

    series = models.ForeignKey(
        EventSeries,
        null=True,
        blank=True,
        related_name="events",
        on_delete=models.CASCADE,
    )

    type = models.PositiveSmallIntegerField(
        choices=((et.value, et.name) for et in EventType),
        default=EventType.GENERAL,
    )
    status = models.PositiveSmallIntegerField(
        choices=((es.value, es.name) for es in EventStatus),
        default=EventStatus.DRAFT,
    )
    module = models.PositiveSmallIntegerField(
        choices=((m.value, m.name) for m in Module),
        null=True,
        blank=True,
    )

    course = models.ForeignKey(
        "activity.ProgramCourse",
        null=True,
        blank=True,
        related_name="events",
        on_delete=models.SET_NULL,
    )

    max_registrations = models.PositiveSmallIntegerField(null=True, blank=True)

    poster = VersatileImageField(
        blank=True,
        null=True,
        upload_to=get_event_poster_name,
        verbose_name=_("poster"),
    )
    picture = VersatileImageField(
        blank=True,
        null=True,
        upload_to=get_event_picture_name,
        verbose_name=_("image"),
    )

    theme = models.ForeignKey(
        "theme.Theme",
        null=True,
        blank=True,
        related_name="events",
        on_delete=models.SET_NULL,
    )

    __title = None
    __time_from = None

    objects = EventQuerySet.as_manager()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.__title = self.title
        self.__time_from = self.time_from

    @cached_property
    def title_locale(self) -> str:
        return (
            self.title.get(translation.get_language()) or list(self.title.values())[0]
        )

    @cached_property
    def frontend_url(self) -> str | None:
        from comunicat.template_tags.comunicat_tags import full_url

        if self.series:
            # TODO: Hardcoded temporarily
            if self.module == Module.ORG:
                if self.series.code == "sopars":
                    full_url(
                        path="activity/dinners",
                        module=self.module,
                    )
                if self.series.code == "dinars":
                    full_url(
                        path="activity/lunches",
                        module=self.module,
                    )
            return None

        if (
            self.type == EventType.COURSE
            and self.module == Module.ORG
            and self.course
            and self.course.program.type == ProgramType.ESPLAI
        ):
            full_url(
                path="activity/kids",
                module=self.module,
            )

        if self.type in (EventType.REHEARSAL, EventType.WORKSHOP, EventType.COURSE):
            return None

        return full_url(
            path=f"calendar/event/{self.time_from.strftime('%Y/%m/%d')}/{self.code}",
            module=self.module,
        )

    def __str__(self) -> str:
        return f"{self.time_from.strftime('%Y-%m-%d')} - {self.title_locale}"

    def clean(self):
        validation_errors = {}

        if self.time_to < self.time_from:
            validation_errors["time_to"] = _(
                "The end time must be greater than start time."
            )

        if self.course:
            if self.course.program.module != self.module:
                validation_errors["module"] = _(
                    "The module must match the course program module."
                )
            if self.type != EventType.COURSE:
                validation_errors["type"] = _("The type must be COURSE.")
            if (
                self.course.date_from
                > timezone.localdate(self.time_from)
                > self.course.date_to
            ):
                validation_errors["time_from"] = _(
                    "The start time must be within the course dates."
                )

        if self.series:
            if self.series.module != self.module:
                validation_errors["module"] = _(
                    "The module must match the series module."
                )
            if self.series.type != self.type:
                validation_errors["type"] = _("The type must match the series type.")

        if validation_errors:
            raise ValidationError(validation_errors)

    def sync(self):
        if self.course:
            import activity.tasks

            # Sync program with Google Drive
            transaction.on_commit(
                lambda: activity.tasks.sync_program.delay(
                    program_id=self.course.program_id
                )
            )
        else:  # noqa: C901
            import event.tasks

            # Sync event with Google Drive
            transaction.on_commit(
                lambda: event.tasks.sync_event.delay(event_id=self.id)
            )

    def save(self, *args, **kwargs):  # noqa: C901
        import event.tasks

        if self.series:
            if not any(self.title.values()):
                self.title = self.series.title
            if not any(self.description.values()):
                self.description = self.series.description
            if not self.module and self.module != self.series.module:
                self.module = self.series.module
            if not self.theme or self.series.theme and self.theme != self.series.theme:
                self.theme = self.series.theme

        if self.course:
            if not any(self.title.values()):
                self.title = self.course.program.name
            if not self.module and self.module != self.course.program.module:
                self.module = self.course.program.module
            self.type = EventType.COURSE

        if not self.code:
            locale = (
                LOCALE_BY_MODULE[self.module] if self.module else settings.LANGUAGE_CODE
            )
            code_normalized = unicodedata.normalize(
                "NFKD",
                re.sub(
                    r"[^\w\-]",
                    "",
                    self.title.get(locale).replace(" ", "-"),
                ),
            ).lower()
            self.code = "".join(
                [c for c in code_normalized if unicodedata.category(c) != "Mn"]
            )

        if self.module and self.status == EventStatus.PUBLISHED:
            if GOOGLE_ENABLED_BY_MODULE[self.module]["calendar"]:
                transaction.on_commit(
                    lambda: event.tasks.create_or_update_event.delay(event_id=self.id)
                )

            if GOOGLE_ENABLED_BY_MODULE[self.module]["photos"]:
                if self.title != self.__title or timezone.localdate(
                    self.time_from
                ) != timezone.localdate(self.__time_from):
                    transaction.on_commit(
                        lambda: event.tasks.create_or_update_album.delay(
                            event_id=self.id
                        )
                    )
        elif hasattr(self, "google_event"):
            transaction.on_commit(lambda: self.google_event.delete())

        self.sync()

        if self.module == Module.TOWERS:
            import pinyator.tasks

            transaction.on_commit(
                lambda: pinyator.tasks.update_or_create_event.delay(event_id=self.id)
            )

        super().save(*args, **kwargs)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                "code",
                Trunc(
                    "time_from",
                    "day",
                    output_field=models.DateTimeField(),
                    tzinfo=ZoneInfo(settings.TIME_ZONE),
                ),
                condition=Q(status=EventStatus.PUBLISHED),
                name="event_event_code_time_from_unique",
            )
        ]


class EventModule(StandardModel, Timestamps):
    event = models.ForeignKey(Event, related_name="modules", on_delete=models.CASCADE)
    # This is the module where the event is offered for registration, not who can register based on membership
    module = models.PositiveSmallIntegerField(
        choices=((m.value, m.name) for m in Module),
    )
    team = models.ForeignKey(
        "legal.Team",
        related_name="event_modules",
        blank=True,
        null=True,
        on_delete=models.CASCADE,
    )

    require_signup = models.BooleanField(default=True)
    require_approve = models.BooleanField(default=False)
    require_user = models.BooleanField(default=True)

    def clean(self):
        if self.team and self.module != self.team.group.module:
            raise ValidationError({"size": _("Team's module must match module.")})

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)

        event_modules = [
            (
                event_module_obj.module,
                event_module_obj.team and event_module_obj.team.type,
            )
            for event_module_obj in self.event.modules.all()
        ]
        self.event.title = get_event_title(
            event_title=self.event.title,
            event_type=self.event.type,
            modules=event_modules,
        )
        self.event.save(update_fields=("title",))

    class Meta:
        unique_together = ("event", "module", "team")


class EventPrice(StandardModel, Timestamps):
    event = models.ForeignKey(Event, related_name="prices", on_delete=models.PROTECT)

    module = models.PositiveSmallIntegerField(
        choices=((m.value, m.name) for m in Module),
        null=True,
        blank=True,
    )

    age_from = models.PositiveSmallIntegerField(blank=True, null=True)
    age_to = models.PositiveSmallIntegerField(blank=True, null=True)

    min_registrations = models.PositiveSmallIntegerField(default=0)

    amount = MoneyField(
        max_digits=7, decimal_places=2, null=True, blank=True, default_currency="SEK"
    )

    def __str__(self) -> str:
        if self.module:
            return f"{Module(self.module).name} - {self.event} - {self.amount}"

        return f"{self.event} - {self.amount}"

    class Meta:
        unique_together = ("event", "module", "age_from", "age_to")


class EventQuestion(StandardModel, Timestamps):
    event = models.ForeignKey(Event, related_name="questions", on_delete=models.PROTECT)

    title = JSONField(default=language_field_default)
    type = models.PositiveSmallIntegerField(
        choices=((eqt.value, eqt.name) for eqt in EventQuestionType),
        default=EventQuestionType.SHORT,
    )

    is_required = models.BooleanField(default=True)

    order = models.PositiveSmallIntegerField(default=0)

    data = models.JSONField(default=dict, blank=True)

    @cached_property
    def title_locale(self) -> str:
        return (
            self.title.get(translation.get_language()) or list(self.title.values())[0]
        )

    def __str__(self) -> str:
        return f"{self.event} - {self.title_locale}"

    def clean(self):
        validation_errors = {}
        if (
            self.data
            and EVENT_QUESTION_TYPE_FIELDS[self.type] is not None
            and any(
                [
                    field not in self.data
                    for field in EVENT_QUESTION_TYPE_FIELDS[self.type]
                ]
            )
        ):
            validation_errors["data"] = _(
                "The data field doesn't contain the required keys."
            )

        if validation_errors:
            raise ValidationError(validation_errors)

    def save(self, *args, **kwargs):
        if not self.data and EVENT_QUESTION_TYPE_FIELDS[self.type] is not None:
            self.data = {
                field: language_field_default(value=[])
                for field in EVENT_QUESTION_TYPE_FIELDS[self.type]
            }

        super().save(*args, **kwargs)

    class Meta:
        unique_together = ("event", "order")


class EventSignup(StandardModel, Timestamps):
    event = models.ForeignKey(Event, related_name="signups", on_delete=models.PROTECT)

    module = models.PositiveSmallIntegerField(
        choices=((m.value, m.name) for m in Module),
        null=True,
        blank=True,
    )

    time_from = models.DateTimeField(blank=True, null=True)
    time_to = models.DateTimeField(blank=True, null=True)

    max_registrations = models.PositiveSmallIntegerField(null=True, blank=True)

    objects = EventSignupQuerySet.as_manager()

    def __str__(self) -> str:
        if self.module:
            return f"{Module(self.module).name} - {self.event}"

        return str(self.event)

    class Meta:
        unique_together = ("event", "module")


class EventReminder(StandardModel, Timestamps):
    event = models.ForeignKey(Event, related_name="reminders", on_delete=models.PROTECT)

    module = models.PositiveSmallIntegerField(
        choices=((m.value, m.name) for m in Module),
        null=True,
        blank=True,
    )

    newsletter = models.ForeignKey(
        "notify.Newsletter",
        blank=True,
        null=True,
        related_name="event_reminders",
        on_delete=models.CASCADE,
    )

    template = models.ForeignKey(
        "notify.EmailTemplate",
        related_name="event_reminders",
        on_delete=models.CASCADE,
    )

    status = models.PositiveSmallIntegerField(
        choices=((ers.value, ers.name) for ers in EventReminderStatus),
        default=EventReminderStatus.SCHEDULED,
    )

    time = models.DateTimeField(blank=True, null=True)

    def __str__(self) -> str:
        if self.module:
            return f"{Module(self.module).name} - {self.event}"

        return str(self.event)

    def clean(self):
        validation_errors = {}
        if self.template.type != EmailTemplateType.EVENT_REMINDER:
            validation_errors["template"] = _(
                "The email template type must be EVENT_REMINDER."
            )
        if self.module:
            if self.template.module != self.module:
                validation_errors["template"] = _(
                    "The email template module must match the event reminder module."
                )
        elif self.template.module != self.event.module:
            validation_errors["template"] = _(
                "The email template module must match the event module."
            )

        if validation_errors:
            raise ValidationError(validation_errors)

    class Meta:
        unique_together = ("event", "module", "newsletter")


# TODO: Multilanguage support
class EventRequirement(StandardModel, Timestamps):
    name = models.CharField(max_length=255)
    type = models.PositiveSmallIntegerField(
        choices=((et.value, et.name) for et in EventRequirementType),
    )

    only_signup = models.BooleanField(default=True)

    event = models.ForeignKey(
        Event, related_name="requirements", on_delete=models.CASCADE
    )


class EventAccounts(StandardModel, Timestamps):
    event = models.OneToOneField(
        Event, related_name="accounts", on_delete=models.CASCADE
    )

    registration_debit = models.ForeignKey(
        "payment.Account",
        related_name="event_accounts_registration_debit",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )
    registration_credit = models.ForeignKey(
        "payment.Account",
        related_name="event_accounts_registration_credit",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )

    def __str__(self) -> str:
        return str(self.event)

    class Meta:
        verbose_name = _("event accounts")
        verbose_name_plural = _("event accounts")


class EventLink(StandardModel, Timestamps):
    event = models.ForeignKey(Event, related_name="links", on_delete=models.CASCADE)

    title = JSONField(default=language_field_default)
    external_url = JSONField(default=language_field_default)

    order = models.PositiveSmallIntegerField(default=0)

    def __str__(self) -> str:
        return f"{self.title} - {self.event}"

    class Meta:
        verbose_name = _("event link")
        verbose_name_plural = _("event links")


# TODO: Handle registrations without users (external)
class Registration(StandardModel, Timestamps):
    event = models.ForeignKey(
        Event, related_name="registrations", on_delete=models.CASCADE
    )
    entity = models.ForeignKey(
        "payment.Entity", related_name="registrations", on_delete=models.CASCADE
    )

    # Track who made the registration
    owner = models.ForeignKey(
        "payment.Entity", related_name="owned_registrations", on_delete=models.CASCADE
    )

    status = models.PositiveSmallIntegerField(
        choices=((rs.value, rs.name) for rs in RegistrationStatus),
        default=RegistrationStatus.REQUESTED,
    )

    has_attended = models.BooleanField(default=False)

    line = models.OneToOneField(
        "payment.PaymentLine",
        related_name="registration",
        blank=True,
        null=True,
        on_delete=models.PROTECT,
    )

    price = models.ForeignKey(
        EventPrice,
        blank=True,
        null=True,
        related_name="registrations",
        on_delete=models.PROTECT,
    )

    data = models.JSONField(default=dict, blank=True)

    token = models.CharField(
        max_length=255, default=comunicat.utils.crypto.gen_random_token, unique=True
    )

    __status = None
    __line = None

    objects = RegistrationQuerySet.as_manager()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.__status = self.status
        self.__line = self.line

    def __str__(self) -> str:
        return f"{self.event} - {self.entity}"

    @cached_property
    def is_active(self) -> bool:
        return self.status == RegistrationStatus.ACTIVE

    def save(self, *args, **kwargs):
        if self.pk:
            if self.status != self.__status:
                RegistrationLog.objects.create(
                    registration_id=self.id, status=self.status
                )
            if self.line != self.__line:
                if self.line:
                    self.line.item = self
                    self.line.save(
                        update_fields=(
                            "item_type",
                            "item_id",
                        )
                    )
                if self.__line:
                    self.__line.item = None
                    self.__line.save(
                        update_fields=(
                            "item_type",
                            "item_id",
                        )
                    )

        if self.event:
            self.event.sync()

        if not self.pk or self.status != self.__status:
            import event.tasks

            if GOOGLE_ENABLED_BY_MODULE[self.event.module]["calendar"]:
                transaction.on_commit(
                    lambda: event.tasks.create_or_update_event.delay(
                        event_id=self.event_id, registration_id=self.id
                    )
                )

        import integration.tasks
        import pinyator.tasks

        transaction.on_commit(
            lambda: pinyator.tasks.update_or_create_registration.delay(
                registration_id=self.id
            )
        )

        integration.tasks.update_wallet_event_passes.apply_async_on_commit(
            countdown=10,
            kwargs=dict(registration_id=self.id),
        )

        super().save(*args, **kwargs)

    class Meta:
        unique_together = ("event", "entity")


class RegistrationLog(StandardModel, Timestamps):
    registration = models.ForeignKey(
        "Registration", related_name="logs", on_delete=models.CASCADE
    )
    status = models.PositiveSmallIntegerField(
        choices=((rs.value, rs.name) for rs in RegistrationStatus),
    )


# TODO: Maybe add type?
class AgendaItem(StandardModel, Timestamps):
    name = JSONField(default=language_field_default)

    description = JSONField(default=language_field_default)

    time_from = models.DateTimeField()
    time_to = models.DateTimeField(null=True, blank=True)

    event = models.ForeignKey(
        Event, related_name="agenda_items", on_delete=models.CASCADE
    )

    objects = AgendaItemQuerySet.as_manager()


class GoogleCalendar(StandardModel, Timestamps):
    name = models.CharField(max_length=255)
    external_id = models.CharField(max_length=255, unique=True)

    language = models.CharField(max_length=255)

    is_primary = models.BooleanField(default=False)

    google_integration = models.ForeignKey(
        "integration.GoogleIntegration",
        related_name="google_calendars",
        on_delete=models.CASCADE,
    )


class GoogleCalendarDefault(StandardModel, Timestamps):
    google_calendar = models.ForeignKey(
        GoogleCalendar, related_name="google_defaults", on_delete=models.CASCADE
    )
    type = models.PositiveSmallIntegerField(
        choices=((et.value, et.name) for et in EventType),
        default=EventType.GENERAL,
        unique=True,
    )


# TODO: Attendance, allow syncing with registrations
class GoogleEvent(StandardModel, Timestamps):
    event = models.OneToOneField(
        Event, related_name="google_event", on_delete=models.CASCADE
    )
    google_calendar = models.ForeignKey(
        GoogleCalendar, related_name="google_events", on_delete=models.CASCADE
    )
    external_id = models.CharField(max_length=255, unique=True)

    def __str__(self) -> str:
        return f"{Module(self.google_calendar.google_integration.module).name} - {self.external_id}"


@receiver(pre_delete, sender=GoogleEvent)
def event_on_delete(sender, instance, using, **kwargs):
    import event.api.google_calendar

    event.api.google_calendar.delete_google_event(google_event_id=instance.id)


# TODO: Perhaps move this to its own app
class GoogleAlbum(StandardModel, Timestamps):
    event = models.OneToOneField(
        Event, related_name="google_album", on_delete=models.CASCADE
    )
    google_integration = models.ForeignKey(
        "integration.GoogleIntegration",
        related_name="google_albums",
        on_delete=models.CASCADE,
    )
    external_id = models.CharField(max_length=255, unique=True)

    def __str__(self) -> str:
        return f"{Module(self.google_integration.module).name} - {self.external_id}"


class GooglePhotosAlbum(StandardModel, Timestamps):
    album = models.OneToOneField(
        GoogleAlbum, related_name="photos_album", on_delete=models.CASCADE
    )
    external_id = models.CharField(max_length=255, unique=True)

    def __str__(self) -> str:
        return (
            f"{Module(self.album.google_integration.module).name} - {self.external_id}"
        )

    def save(self, *args, **kwargs):
        if self.external_id:
            self.external_id = self.external_id.split("/")[-1].split("?")[0]

        super().save(*args, **kwargs)


class GoogleDriveAlbum(StandardModel, Timestamps):
    album = models.OneToOneField(
        GoogleAlbum, related_name="drive_album", on_delete=models.CASCADE
    )
    external_id = models.CharField(max_length=255, unique=True)

    def __str__(self) -> str:
        return (
            f"{Module(self.album.google_integration.module).name} - {self.external_id}"
        )

    def save(self, *args, **kwargs):
        if self.external_id:
            self.external_id = self.external_id.split("/")[-1].split("?")[0]

        super().save(*args, **kwargs)


@receiver(pre_delete, sender=GoogleAlbum)
def album_on_delete(sender, instance, using, **kwargs):
    import event.api.google_album

    event.api.google_album.delete_google_album(google_album_id=instance.id)
