from enum import IntEnum


class SponsorshipType(IntEnum):
    GENERAL = 10
    EVENT = 20


class SponsorshipStatus(IntEnum):
    DRAFT = 10
    PUBLISHED = 20
    DELETED = 30


class RewardType(IntEnum):
    GENERAL = 10
    PRODUCT = 20
    NEWSLETTER = 30
    DIPLOMA = 40


class EntityTierStatus(IntEnum):
    REQUESTED = 10
    PROCESSING = 20
    ACTIVE = 30
    CANCELLED = 40
    EXPIRED = 50
