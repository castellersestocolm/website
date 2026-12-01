from uuid import UUID

from django.template.loader import render_to_string
from django.utils import translation
from weasyprint import HTML

from comunicat.consts import LOCALE_BY_MODULE, TEMPLATE_PDF_BY_MODULE
from comunicat.enums import PDFType
from legal.models import Member
from sponsorship.enums import EntityTierStatus
from sponsorship.models import EntityTier


def get_diploma_html(entity_tier_id: UUID) -> str | None:
    entity_tier_obj = (
        EntityTier.objects.filter(id=entity_tier_id, status=EntityTierStatus.ACTIVE)
        .select_related("tier", "tier__sponsorship", "entity", "entity__user")
        .first()
    )

    if not entity_tier_obj:
        return None

    module = entity_tier_obj.tier.sponsorship.module

    entity_obj = entity_tier_obj.entity
    user_obj = entity_obj.user
    locale = (
        (user_obj.preferred_language if user_obj else None)
        or (entity_obj.preferred_language if entity_obj else None)
        or LOCALE_BY_MODULE[module]
    )

    with translation.override(locale):
        member_obj = (
            Member.objects.filter(team__group__module=module, signature__isnull=False)
            .with_role_name()
            .select_related("user")
            .order_by("-team__group__date_from", "role__order")
            .first()
        )

        if not entity_tier_obj:
            return None

        context = {
            "entity_tier_obj": entity_tier_obj,
            "member_obj": member_obj,
        }
        html_string = render_to_string(
            template_name=TEMPLATE_PDF_BY_MODULE[module][PDFType.SPONSORSHIP_DIPLOMA][
                "pdf"
            ],
            context=context,
        )

    return html_string


def get_diploma_pdf(entity_tier_id: UUID) -> bytes | None:
    html_string = get_diploma_html(entity_tier_id=entity_tier_id)

    if not html_string:
        return None

    html = HTML(string=html_string)
    result = html.write_pdf()

    return result
