from enum import StrEnum


class UserRole(StrEnum):
    FAN = "fan"
    ADMIN = "admin"


USERS_COLLECTION = "users"
