import base64
import importlib
from io import BytesIO
from typing import Any, List
from urllib.parse import urljoin
from uuid import UUID

import markdown
from django.conf import settings
from django.template.defaulttags import register
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.html import format_html
from django.utils.safestring import mark_safe
from django.utils.translation import gettext_lazy as _
from djmoney.money import Money
from phonenumber_field.serializerfields import PhoneNumberField
from PIL import Image
from rest_framework.exceptions import ValidationError

import activity.enums
import comunicat.consts
import event.enums
import membership.enums
import order.enums
import payment.enums
from activity.enums import ProgramCourseRegistrationStatus
from activity.models import ProgramCourseRegistration
from comunicat.consts import ZERO_MONEY
from comunicat.enums import Module
from comunicat.utils.qr import generate_qr_code_base_64
from event.models import Event, Registration
from integration.consts import (
    LANGUAGE_TO_APPLE_WALLET_FILE,
    LANGUAGE_TO_GOOGLE_LOCALE_COUNTRY,
)
from legal.models import Member
from membership.enums import MembershipStatus
from membership.models import Membership
from notify.consts import SETTINGS_BY_MODULE
from order.models import Order, OrderProduct
from payment.consts import PAYMENT_METHOD_FIELD_LABELS, PAYMENT_METHOD_FIELDS
from payment.models import EntityPaymentMethod
from sponsorship.models import EntityTierReward
from user.models import User


@register.simple_tag
def full_url(path: str = "", module: Module | None = None):
    return urljoin(
        f"{settings.HTTP_PROTOCOL}://{getattr(settings, f"MODULE_{Module(module).name}_DOMAIN")if module is not None else settings.DOMAIN}/",
        path,
    )


@register.simple_tag
def full_org_url(path: str = ""):
    return urljoin(f"{settings.HTTP_PROTOCOL}://{settings.MODULE_ORG_DOMAIN}/", path)


@register.simple_tag
def full_towers_url(path: str = ""):
    return urljoin(f"{settings.HTTP_PROTOCOL}://{settings.MODULE_TOWERS_DOMAIN}/", path)


@register.simple_tag
def full_api_url(path: str = "", module: Module | None = None):
    return urljoin(
        f"{settings.HTTP_PROTOCOL}://{'api.' + getattr(settings, f'MODULE_{Module(module).name}_DOMAIN') if module is not None else settings.DOMAIN}/",
        path,
    )


@register.simple_tag
def full_org_api_url(path: str = ""):
    return full_api_url(path=path, module=Module.ORG)


@register.simple_tag
def full_towers_api_url(path: str = ""):
    return full_api_url(path=path, module=Module.ORG)


@register.simple_tag
def full_static(path: str):
    return urljoin(
        f"{settings.HTTP_PROTOCOL}://{settings.DOMAIN}{settings.STATIC_URL}/", path
    )


@register.simple_tag
def full_org_static(path: str):
    return urljoin(
        f"{settings.HTTP_PROTOCOL}://{settings.MODULE_ORG_DOMAIN}{settings.STATIC_URL}/",
        path,
    )


@register.simple_tag
def full_towers_static(path: str):
    return urljoin(
        f"{settings.HTTP_PROTOCOL}://{settings.MODULE_TOWERS_DOMAIN}{settings.STATIC_URL}/",
        path,
    )


@register.simple_tag
def full_media(path: str):
    return urljoin(
        f"{settings.HTTP_PROTOCOL}://{settings.DOMAIN}{settings.MEDIA_URL}/", path
    )


@register.filter
def settings_value(name: str):
    return getattr(settings, name, "")


@register.filter
def get_attr(obj: Any, name: str):
    return getattr(obj, name, "")


@register.filter
def get_value(data: dict, value: Any):
    return data.get(value, "")


@register.filter
def consts_comunicat(name: str):
    return getattr(comunicat.consts, name, "")


@register.filter
def enums_membership(name: str):
    return getattr(membership.enums, name, "")


@register.filter
def enums_activity(name: str):
    return getattr(activity.enums, name, "")


@register.filter
def enums_event(name: str):
    return getattr(event.enums, name, "")


@register.filter
def enums_payment(name: str):
    return getattr(payment.enums, name, "")


@register.filter
def enums_order(name: str):
    return getattr(order.enums, name, "")


@register.filter
def labels_event(name: str):
    return getattr(event.enums, name, "").labels


@register.filter
def labels_order(name: str):
    return getattr(order.enums, name, "").labels


@register.filter
def module_settings_value(module: Module, name: str):
    return getattr(settings, f"MODULE_{Module(module).name}_{name}", "")


@register.filter
def date_is_future(date: timezone.datetime.date) -> bool:
    return date >= timezone.localdate()


@register.filter
def date_add_days(date: timezone.datetime.date, days: int) -> timezone.datetime.date:
    return date + timezone.timedelta(days=days)


@register.filter
def subtract(value, arg):
    return value - arg


@register.simple_tag
def registration_by_event_and_user(
    registration_objs: List[Registration], event_obj: Event, user_obj: User
):
    return (
        [
            registration_obj
            for registration_obj in registration_objs
            if registration_obj.event == event_obj
            and registration_obj.entity.user
            and registration_obj.entity.user == user_obj
        ]
        + [None]
    )[0]


@register.filter
def localise(text: dict[str]) -> str:
    locale = translation.get_language()
    return text.get(locale)


@register.filter
def order_amount(order_obj: Order) -> Money:
    return sum(
        [order_product_obj.amount for order_product_obj in order_obj.products.all()]
    ) + (order_obj.delivery.amount if order_obj.delivery else ZERO_MONEY)


@register.filter
def registrations_amount(registration_objs: list[Registration]) -> Money:
    return (
        sum(
            [
                (
                    registration_obj.line.amount
                    if registration_obj.line
                    else registration_obj.price.amount
                )
                for registration_obj in registration_objs
                if registration_obj.line or registration_obj.price
            ]
        )
        or ZERO_MONEY
    )


@register.filter
def membership_amount(membership_obj: Membership, only_active: bool = True) -> Money:
    return (
        sum(
            [
                membership_module_obj.amount
                for membership_module_obj in membership_obj.all_modules
                if membership_module_obj.status == MembershipStatus.ACTIVE
                or not only_active
            ]
        )
        or ZERO_MONEY
    )


@register.filter
def membership_amount_active(membership_obj: Membership) -> Money:
    return membership_amount(membership_obj=membership_obj, only_active=True)


@register.filter
def membership_amount_all(membership_obj: Membership) -> Money:
    return membership_amount(membership_obj=membership_obj, only_active=False)


@register.filter
def program_course_registrations_amount(
    program_course_registration_objs: list[ProgramCourseRegistration],
    only_active: bool = True,
) -> Money:
    return (
        sum(
            [
                program_course_registration_obj.amount
                for program_course_registration_obj in program_course_registration_objs
                if program_course_registration_obj.status
                == ProgramCourseRegistrationStatus.ACTIVE
                or not only_active
            ]
        )
        or ZERO_MONEY
    )


@register.filter
def membership_module_names(membership_obj: Membership) -> list[str]:
    return [
        SETTINGS_BY_MODULE[membership_module_obj.module]["name"]
        for membership_module_obj in membership_obj.all_modules
    ]


@register.filter
def payment_entity_payment_method_data_sorted(
    entity_payment_method_obj: EntityPaymentMethod,
) -> list[tuple[str, str]]:
    return (
        [
            (field, entity_payment_method_obj.data.get(field, ""))
            for field in PAYMENT_METHOD_FIELDS[entity_payment_method_obj.method]
        ]
        if PAYMENT_METHOD_FIELDS.get(entity_payment_method_obj.method)
        else []
    )


@register.filter
def payment_entity_payment_method_field_label(
    field: str, locale: str | None = None
) -> str:
    field_str = (
        PAYMENT_METHOD_FIELD_LABELS[field]
        if field in PAYMENT_METHOD_FIELD_LABELS
        else field.capitalize()
    )

    if locale is not None:
        with translation.override(language=locale):
            field_str = str(field_str)

    return field_str


@register.filter
def format_money(amount: Money) -> str:
    return f"{'{:,}'.format(int(amount.amount)).replace(',', ' ')} {amount.currency}"


@register.filter
def format_money_2f(amount: Money) -> str:
    return f"{"{0:,.2f}".format(amount.amount).replace(',', ' ').replace('.', ',')} {amount.currency}"


@register.filter
def format_enum(enum: str, value):
    enum_module = importlib.import_module(".".join(enum.split(".")[:-1]))
    enum_class = getattr(enum_module, enum.split(".")[-1])
    return enum_class(value).name


@register.filter
def format_text(text: str) -> str:
    return mark_safe(
        format_html(
            "".join(
                [markdown.markdown(text=text_line) for text_line in text.split("\n")]
            )
        )
    )


@register.filter
def format_phone(phone: str | None) -> str:
    if not phone:
        return ""

    try:
        phone_field = PhoneNumberField().to_internal_value(phone)
    except ValidationError:
        return phone

    if str(phone_field.country_code) == settings.MODULE_ALL_PHONE_COUNTRY_CODE:
        return phone_field.as_national

    return phone_field.as_international


@register.filter
def order_products_quantity(
    order_product_order_objs: list[tuple[OrderProduct, Order]],
) -> Money:
    return sum(
        [
            order_product_obj.quantity
            for order_product_obj, __ in order_product_order_objs
        ]
    )


@register.filter
def event_entity_tuple(event_id: UUID, entity_id: UUID) -> bool:
    return event_id, entity_id


@register.filter
def registration_keys_if_attended(
    registration_keys: list[tuple[UUID, UUID]], event_entity_tuple: tuple[UUID, UUID]
) -> bool:
    print(registration_keys, event_entity_tuple)
    return event_entity_tuple in registration_keys


@register.filter
def order_event_title(title: str) -> str:
    if len(title) < 15:
        return title

    return title[:15].strip() + "..."


@register.filter
def list_to_str(elements: list[str]) -> str:
    if len(elements) == 1:
        return elements[0]

    return ", ".join(elements[:-1]) + " " + _("and") + " " + elements[-1]


@register.filter
def qr_code_src(text: str) -> str:
    img_b64 = generate_qr_code_base_64(text=text)

    return f"data:image/png;base64,{img_b64}"


@register.filter
def language_to_google_locale_country(locale: str) -> str:
    if locale not in LANGUAGE_TO_GOOGLE_LOCALE_COUNTRY:
        return LANGUAGE_TO_GOOGLE_LOCALE_COUNTRY[settings.LANGUAGE_CODE]
    return LANGUAGE_TO_GOOGLE_LOCALE_COUNTRY[locale]


@register.simple_tag
def current_language_to_google_locale_country() -> str:
    return language_to_google_locale_country(locale=translation.get_language())


@register.simple_tag
def integration_apple_wallet_url_from_token(
    token: str, module: Module | None = None
) -> str:
    path = reverse("api:1.0:integration_apple_wallet-pass_loyalty") + "?token=" + token

    return full_api_url(path=path, module=module)


@register.simple_tag
def integration_org_apple_wallet_url_from_token(token: str) -> str:
    return integration_apple_wallet_url_from_token(token=token, module=Module.ORG)


@register.simple_tag
def integration_towers_apple_wallet_url_from_token(token: str) -> str:
    return integration_apple_wallet_url_from_token(token=token, module=Module.TOWERS)


@register.simple_tag
def integration_apple_wallet_url_from_token_event(
    token: str, module: Module | None = None
) -> str:
    path = reverse("api:1.0:integration_apple_wallet-pass_event") + "?token=" + token

    return full_api_url(path=path, module=module)


@register.simple_tag
def integration_org_apple_wallet_url_from_token_event(token: str) -> str:
    return integration_apple_wallet_url_from_token_event(token=token, module=Module.ORG)


@register.simple_tag
def integration_towers_apple_wallet_url_from_token_event(token: str) -> str:
    return integration_apple_wallet_url_from_token_event(
        token=token, module=Module.TOWERS
    )


@register.filter
def language_to_apple_wallet_file(locale: str) -> str:
    if locale not in LANGUAGE_TO_APPLE_WALLET_FILE:
        return LANGUAGE_TO_APPLE_WALLET_FILE[settings.LANGUAGE_CODE]
    return LANGUAGE_TO_APPLE_WALLET_FILE[locale]


@register.simple_tag
def current_language_to_apple_wallet_file() -> str:
    return language_to_apple_wallet_file(locale=translation.get_language())


@register.filter
def member_signature_base_64(member_obj: Member) -> str:
    img = Image.open(member_obj.signature)

    img_file = BytesIO()
    img.save(img_file, format="PNG")

    img_bytes = img_file.getvalue()
    img_b64 = base64.b64encode(img_bytes).decode("utf-8")

    return f"data:image/png;base64,{img_b64}"


@register.filter
def entity_tier_reward_preview_base_64(entity_tier_reward_obj: EntityTierReward) -> str:
    img = Image.open(entity_tier_reward_obj.preview)

    img_file = BytesIO()
    img.save(img_file, format="PNG")

    img_bytes = img_file.getvalue()
    img_b64 = base64.b64encode(img_bytes).decode("utf-8")

    return f"data:image/png;base64,{img_b64}"
