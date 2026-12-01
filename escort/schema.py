"""OpenAPI contract for the dating-site API only (the frontend generates its types from it)."""

from drf_spectacular.extensions import OpenApiAuthenticationExtension


class MemberSessionScheme(OpenApiAuthenticationExtension):
    target_class = "escort.auth.MemberSessionAuthentication"
    name = "MemberSession"

    def get_security_definition(self, auto_schema):
        return {"type": "apiKey", "in": "cookie", "name": "ec_session"}


def only_escort_endpoints(endpoints):
    return [
        e
        for e in endpoints
        if e[0].startswith("/api/escort/")
        and not e[0].startswith("/api/escort/schema")
        and not e[0].startswith("/api/escort/manage")
        and not e[0].startswith("/api/escort/admin")
    ]


SCHEMA_SETTINGS = {
    "TITLE": "EliteCompanions API",
    "DESCRIPTION": "Dating-site API. Member session cookie + CSRF.",
    "VERSION": "0.1.0",
    "SCHEMA_PATH_PREFIX": r"/api/escort",
    "SCHEMA_PATH_PREFIX_TRIM": False,
    "PREPROCESSING_HOOKS": ["escort.schema.only_escort_endpoints"],
    "SERVERS": [],
    "COMPONENT_SPLIT_REQUEST": True,
    # Several models have a nested `Status`; give each a distinct schema name.
    "ENUM_NAME_OVERRIDES": {
        "CompanionStatusEnum": "escort.models.companion.CompanionProfile.Status",
        # Photos and ID checks share the same pending/approved/rejected set.
        "ModerationStatusEnum": "escort.models.companion.Photo.Status",
        "ReviewStatusEnum": "escort.models.social.Review.Status",
        "ReportStatusEnum": "escort.models.social.Report.Status",
    },
}
