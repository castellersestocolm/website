from uuid import UUID

from dateutil.relativedelta import relativedelta
from django.db import transaction
from django.db.models import Prefetch
from django.utils import timezone

import notify.tasks
from comunicat.enums import Module
from notify.enums import EmailType
from sponsorship.api.tier import get_tier_price
from sponsorship.enums import EntityTierStatus
from sponsorship.models import EntityTier, Reward, RewardGroup, Tier


@transaction.atomic
def create(
    entity_id: UUID,
    tier_id: UUID,
    module: Module,
    reward_groups: list[dict] | None = None,
) -> EntityTier:
    tier_obj = (
        Tier.objects.filter(id=tier_id)
        .prefetch_related(
            Prefetch(
                "reward_groups",
                (
                    RewardGroup.objects.prefetch_related(
                        Prefetch(
                            "rewards",
                            (
                                Reward.objects.with_name()
                                .with_description()
                                .order_by("type", "name_locale")
                            ),
                        ),
                    ).order_by("order")
                ),
            ),
        )
        .first()
    )

    tier_price_obj = get_tier_price(entity_id=entity_id, tier_id=tier_id)

    date_from = timezone.localdate()
    date_to = date_from + relativedelta(
        days=tier_obj.length_days - 1,
        months=tier_obj.length_months,
        years=tier_obj.length_years,
    )

    entity_tier_obj, __ = EntityTier.objects.update_or_create(
        entity_id=entity_id,
        tier_id=tier_id,
        status=EntityTierStatus.REQUESTED,
        defaults={
            "price": tier_price_obj,
            "date_from": date_from,
            "date_to": date_to,
        },
    )

    rewards_by_group_id = {
        reward_group["id"]: reward_group["rewards"]
        for reward_group in reward_groups or []
    }

    for reward_group_obj in tier_obj.reward_groups.all():
        rewards = rewards_by_group_id.get(reward_group_obj.id, [])

        if not rewards and not (
            reward_group_obj.min_rewards
            == reward_group_obj.max_rewards
            == reward_group_obj.rewards.count()
        ):
            assert (
                reward_group_obj.min_rewards
                <= len(rewards)
                <= reward_group_obj.max_rewards
            )

    return entity_tier_obj


@transaction.atomic
def complete_entity_tiers(
    entity_tier_ids: list[UUID],
    is_completed: bool = True,
    with_notify: bool = True,
) -> bool:
    entity_tier_objs = list(
        EntityTier.objects.filter(
            id__in=entity_tier_ids,
            status__lte=EntityTierStatus.PROCESSING,
        )
        .select_related("tier", "tier__sponsorship")
        .distinct()
    )

    if not entity_tier_objs:
        return False

    entity_tier_status = (
        EntityTierStatus.ACTIVE if is_completed else EntityTierStatus.PROCESSING
    )

    for entity_tier_obj in entity_tier_objs:
        entity_tier_obj.status = entity_tier_status

    EntityTier.objects.bulk_update(entity_tier_objs, fields=("status",))

    for entity_tier_obj in entity_tier_objs:
        if with_notify:
            transaction.on_commit(
                lambda: notify.tasks.send_entity_tier_email.delay(
                    entity_tier_id=entity_tier_obj.id,
                    email_type=EmailType.SPONSORSHIP_PAID,
                    module=entity_tier_obj.tier.sponsorship.module,
                )
            )

        transaction.on_commit(
            lambda: notify.tasks.send_donation_message_slack.delay(
                entity_tier_id=entity_tier_obj.id,
            )
        )

    return True
