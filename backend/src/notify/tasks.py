from uuid import UUID

from celery import shared_task

from comunicat.enums import Module
from notify.api.email import send_email
from notify.api.slack.chat import (
    send_contact_message,
    send_donation_message,
    send_order_message,
    send_registration_message,
    send_user_message,
)
from notify.api.template import (
    get_contact_message_email_render,
    get_email_template_render,
    get_entity_tier_email_render,
    get_generic_email_render,
    get_order_email_render,
    get_payment_email_render,
    get_payment_request_email_render,
    get_program_course_registration_email_renders,
    get_registration_email_renders,
    get_user_email_render,
)
from notify.enums import EmailStatus, EmailType
from notify.models import Email


@shared_task(rate_limit="1/s")
def send_user_email(
    email_type: EmailType,
    module: Module,
    user_id: UUID | None = None,
    email: str | None = None,
    context: dict = None,
    locale: str | None = None,
) -> None:
    email_render = get_user_email_render(
        email_type=email_type,
        module=module,
        user_id=user_id,
        email=email,
        context=context,
        locale=locale,
    )

    email_obj = Email.objects.create(
        entity=email_render.entity_obj,
        type=email_type,
        subject=email_render.subject,
        context=email_render.context,
        module=module,
        locale=email_render.locale,
        status=EmailStatus.SENT,
    )

    send_email(
        subject=email_render.subject,
        body=email_render.body,
        from_email=email_render.from_email,
        to=email_render.to_email,
        reply_to=email_render.from_email,
        attachments=email_render.attachments,
        module=module,
    )

    return email_obj


# TODO: Include cases for partial payment with status on each line
@shared_task(rate_limit="1/s")
def send_order_email(
    order_id: UUID,
    email_type: EmailType,
    module: Module,
    email: str | None = None,
    context: dict | None = None,
    locale: str | None = None,
) -> None:
    email_render = get_order_email_render(
        order_id=order_id,
        email_type=email_type,
        module=module,
        email=email,
        context=context,
        locale=locale,
    )

    email_obj = Email.objects.create(
        entity=email_render.entity_obj,
        type=email_type,
        subject=email_render.subject,
        context=email_render.context,
        module=module,
        locale=email_render.locale,
        status=EmailStatus.SENT,
    )

    send_email(
        subject=email_render.subject,
        body=email_render.body,
        from_email=email_render.from_email,
        to=email_render.to_email,
        reply_to=email_render.from_email,
        attachments=[],
        module=module,
    )

    return email_obj


# TODO: Include cases for partial payment with status on each line
@shared_task(rate_limit="1/s")
def send_payment_email(
    payment_id: UUID,
    email_type: EmailType,
    module: Module,
    email: str | None = None,
    context: dict | None = None,
    locale: str | None = None,
) -> None:
    email_render = get_payment_email_render(
        payment_id=payment_id,
        email_type=email_type,
        module=module,
        email=email,
        context=context,
        locale=locale,
    )

    email_obj = Email.objects.create(
        entity=email_render.entity_obj,
        type=email_type,
        subject=email_render.subject,
        context=email_render.context,
        module=module,
        locale=email_render.locale,
        status=EmailStatus.SENT,
    )

    send_email(
        subject=email_render.subject,
        body=email_render.body,
        from_email=email_render.from_email,
        to=email_render.to_email,
        reply_to=email_render.from_email,
        attachments=email_render.attachments,
        module=module,
    )

    return email_obj


# TODO: Include cases for partial payment with status on each line
@shared_task(rate_limit="1/s")
def send_payment_request_email(
    payment_request_id: UUID,
    email_type: EmailType,
    module: Module,
    email: str | None = None,
    context: dict | None = None,
    locale: str | None = None,
) -> None:
    email_render = get_payment_request_email_render(
        payment_request_id=payment_request_id,
        email_type=email_type,
        module=module,
        email=email,
        context=context,
        locale=locale,
    )

    email_obj = Email.objects.create(
        entity=email_render.entity_obj,
        type=email_type,
        subject=email_render.subject,
        context=email_render.context,
        module=module,
        locale=email_render.locale,
        status=EmailStatus.SENT,
    )

    send_email(
        subject=email_render.subject,
        body=email_render.body,
        from_email=email_render.from_email,
        to=email_render.to_email,
        reply_to=email_render.from_email,
        attachments=email_render.attachments,
        module=module,
    )

    return email_obj


# TODO: Sponsorship donate finish
@shared_task(rate_limit="1/s")
def send_entity_tier_email(
    entity_tier_id: UUID,
    email_type: EmailType,
    module: Module,
    email: str | None = None,
    context: dict | None = None,
    locale: str | None = None,
) -> None:
    email_render = get_entity_tier_email_render(
        entity_tier_id=entity_tier_id,
        email_type=email_type,
        module=module,
        email=email,
        context=context,
        locale=locale,
    )

    email_obj = Email.objects.create(
        entity=email_render.entity_obj,
        type=email_type,
        subject=email_render.subject,
        context=email_render.context,
        module=module,
        locale=email_render.locale,
        status=EmailStatus.SENT,
    )

    send_email(
        subject=email_render.subject,
        body=email_render.body,
        from_email=email_render.from_email,
        to=email_render.to_email,
        reply_to=email_render.from_email,
        attachments=email_render.attachments,
        module=module,
    )

    return email_obj


# TODO: Check here if registrations ever allow no-users (like entities)
@shared_task(rate_limit="1/s")
def send_registration_email(
    registration_ids: list[UUID],
    email_type: EmailType,
    module: Module,
    email: str | None = None,
    context: dict | None = None,
    locale: str | None = None,
) -> list[Email]:
    email_renders = get_registration_email_renders(
        registration_ids=registration_ids,
        email_type=email_type,
        module=module,
        email=email,
        context=context,
        locale=locale,
    )
    email_objs = []

    for email_render in email_renders:
        email_objs.append(
            Email.objects.create(
                entity=email_render.entity_obj,
                type=email_type,
                subject=email_render.subject,
                context=email_render.context,
                module=module,
                locale=email_render.locale,
                status=EmailStatus.SENT,
            )
        )

        send_email(
            subject=email_render.subject,
            body=email_render.body,
            from_email=email_render.from_email,
            to=email_render.to_email,
            reply_to=email_render.from_email,
            attachments=[],
            module=module,
        )

    return email_objs


# TODO: Check here if registrations ever allow no-users (like entities)
@shared_task(rate_limit="1/s")
def send_program_course_registration_email(
    registration_ids: list[UUID],
    email_type: EmailType,
    module: Module,
    email: str | None = None,
    context: dict | None = None,
    locale: str | None = None,
) -> list[Email]:
    email_renders = get_program_course_registration_email_renders(
        registration_ids=registration_ids,
        email_type=email_type,
        module=module,
        email=email,
        context=context,
        locale=locale,
    )
    email_objs = []

    for email_render in email_renders:
        email_objs.append(
            Email.objects.create(
                entity=email_render.entity_obj,
                type=email_type,
                subject=email_render.subject,
                context=email_render.context,
                module=module,
                locale=email_render.locale,
                status=EmailStatus.SENT,
            )
        )

        send_email(
            subject=email_render.subject,
            body=email_render.body,
            from_email=email_render.from_email,
            to=email_render.to_email,
            reply_to=email_render.from_email,
            attachments=[],
            module=module,
        )

    return email_objs


@shared_task(rate_limit="1/s")
def send_event_reminder_email(
    email_template_id: UUID,
    email_type: EmailType,
    module: Module,
    entity_id: UUID | None = None,
    event_id: UUID | None = None,
    event_reminder_id: UUID | None = None,
    email: str | None = None,
    context: dict | None = None,
    locale: str | None = None,
) -> Email:
    email_render = get_email_template_render(
        email_template_id=email_template_id,
        email_type=email_type,
        module=module,
        entity_id=entity_id,
        event_id=event_id,
        event_reminder_id=event_reminder_id,
        email=email,
        context=context,
        locale=locale,
    )

    email_obj = Email.objects.create(
        entity=email_render.entity_obj,
        type=email_type,
        subject=email_render.subject,
        context=email_render.context,
        module=module,
        locale=email_render.locale,
        status=EmailStatus.SENT,
        template_id=email_template_id,
    )

    send_email(
        subject=email_render.subject,
        body=email_render.body,
        from_email=email_render.from_email,
        to=email_render.to_email,
        reply_to=email_render.from_email,
        attachments=[],
        module=module,
    )

    return email_obj


@shared_task(rate_limit="1/s")
def send_generic_email(
    email_id: UUID,
) -> Email:
    email_render = get_generic_email_render(email_id=email_id)

    email_obj = email_render.email_obj

    email_obj.status = EmailStatus.SENT
    email_obj.save(update_fields=("status",))

    send_email(
        subject=email_render.subject,
        body=email_render.body,
        from_email=email_render.from_email,
        to=email_render.to_email,
        reply_to=email_render.from_email,
        attachments=[],
        module=email_obj.module,
    )

    return email_obj


# TODO: Send also an email to the person that filled in the contact form
@shared_task(rate_limit="1/s")
def send_contact_message_email(
    contact_message_id: UUID,
) -> Email:
    email_render = get_contact_message_email_render(
        contact_message_id=contact_message_id
    )

    email_obj = Email.objects.create(
        entity=email_render.entity_obj,
        type=EmailType.CONTACT_MESSAGE,
        subject=email_render.subject,
        context=email_render.context,
        module=email_render.module,
        locale=email_render.locale,
        status=EmailStatus.SENT,
    )

    send_email(
        subject=email_render.subject,
        body=email_render.body,
        from_email=email_render.from_email,
        to=email_render.from_email,
        reply_to=email_render.to_email,
        attachments=[],
        module=email_render.module,
    )

    return email_obj


@shared_task(rate_limit="1/s")
def send_order_message_slack(
    order_id: UUID,
) -> None:
    send_order_message(order_id=order_id)


@shared_task(rate_limit="1/s")
def send_contact_message_slack(
    contact_message_id: UUID,
) -> None:
    send_contact_message(contact_message_id=contact_message_id)


@shared_task(rate_limit="1/s")
def send_registration_message_slack(
    registration_id: UUID,
) -> None:
    send_registration_message(registration_id=registration_id)


@shared_task(rate_limit="1/s")
def send_user_message_slack(
    user_id: UUID,
    module: Module,
) -> None:
    send_user_message(user_id=user_id, module=module)


@shared_task(rate_limit="1/s")
def send_donation_message_slack(
    entity_tier_id: UUID,
) -> None:
    send_donation_message(entity_tier_id=entity_tier_id)
