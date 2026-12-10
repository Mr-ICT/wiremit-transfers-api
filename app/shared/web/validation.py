"""Turn Pydantic / FastAPI validation errors into our field errors.

Pydantic's own wording never reaches a client: each error type maps to one field code and one
message template; limits come from the error's context. Unmapped types fall back to
INVALID_VALUE "<field> is invalid." and are logged, so a mapping can be added.

A validator that wants the range message with both limits raises
PydanticCustomError("out_of_range", "...", {"min": "10.00", "max": "1000.00", "currency": "USD"}).
"""

import logging
import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from app.shared.kernel.errors import FieldErrorCode, FieldIssue, FieldLocation

logger = logging.getLogger("app.validation")

BODY = "body"
_LOCATIONS: Mapping[str, FieldLocation] = {
    "body": "body",
    "query": "query",
    "path": "path",
    "header": "header",
    "cookie": "header",  # cookies travel in a header; no cookie location in the contract
}

Context = dict[str, Any]
Rule = Callable[[str, Context], tuple[FieldErrorCode, str, Context]]


def _text(value: Any) -> str:
    return str(value)


def _allowed(ctx: Context) -> list[str]:
    # Pydantic's "expected" reads like "'PENDING', 'PAID' or 'FAILED'".
    return re.findall(r"'([^']*)'", str(ctx.get("expected", "")))


def _subject(field: str) -> str:
    return "The request body" if field == BODY else field


def _rule(code: FieldErrorCode, template: str, context: Callable[[Context], Context]) -> Rule:
    def apply(field: str, ctx: Context) -> tuple[FieldErrorCode, str, Context]:
        values = context(ctx)
        return code, template.format(field=_subject(field), **values), values

    return apply


def _none(_: Context) -> Context:
    return {}


def _range(ctx: Context) -> Context:
    values = {"min": _text(ctx["min"]), "max": _text(ctx["max"])}
    if "currency" in ctx:
        values["currency"] = _text(ctx["currency"])
    return values


def _range_message(field: str, ctx: Context) -> tuple[FieldErrorCode, str, Context]:
    values = _range(ctx)
    suffix = f" {values['currency']}" if "currency" in values else ""
    message = f"{_subject(field)} must be between {values['min']} and {values['max']}{suffix}."
    return FieldErrorCode.OUT_OF_RANGE, message, values


def _one_of(field: str, ctx: Context) -> tuple[FieldErrorCode, str, Context]:
    allowed = _allowed(ctx)
    message = f"{_subject(field)} must be one of {', '.join(allowed)}."
    return FieldErrorCode.INVALID_VALUE, message, {"allowed": allowed}


_UUID = _rule(FieldErrorCode.INVALID_FORMAT, "{field} must be a UUID.", _none)
_NUMBER = _rule(
    FieldErrorCode.INVALID_FORMAT, "{field} must be a number with up to 2 decimals.", _none
)
_WHOLE_NUMBER = _rule(FieldErrorCode.INVALID_FORMAT, "{field} must be a whole number.", _none)
_BOOLEAN = _rule(FieldErrorCode.INVALID_FORMAT, "{field} must be true or false.", _none)
_AT_LEAST = _rule(
    FieldErrorCode.OUT_OF_RANGE,
    "{field} must be at least {min}.",
    lambda c: {"min": _text(c["ge"])},
)
_AT_MOST = _rule(
    FieldErrorCode.OUT_OF_RANGE, "{field} must be at most {max}.", lambda c: {"max": _text(c["le"])}
)
_ABOVE = _rule(
    FieldErrorCode.OUT_OF_RANGE,
    "{field} must be greater than {above}.",
    lambda c: {"above": _text(c["gt"])},
)
_BELOW = _rule(
    FieldErrorCode.OUT_OF_RANGE,
    "{field} must be less than {below}.",
    lambda c: {"below": _text(c["lt"])},
)

RULES: Mapping[str, Rule] = {
    "missing": _rule(FieldErrorCode.REQUIRED, "{field} is required.", _none),
    "uuid_parsing": _UUID,
    "uuid_type": _UUID,
    "decimal_parsing": _NUMBER,
    "decimal_type": _NUMBER,
    "float_parsing": _NUMBER,
    "float_type": _NUMBER,
    "int_parsing": _WHOLE_NUMBER,
    "int_type": _WHOLE_NUMBER,
    "int_from_float": _WHOLE_NUMBER,
    "bool_parsing": _BOOLEAN,
    "bool_type": _BOOLEAN,
    "string_type": _rule(FieldErrorCode.INVALID_FORMAT, "{field} must be text.", _none),
    "string_pattern_mismatch": _rule(
        FieldErrorCode.INVALID_FORMAT, "{field} is not in the expected format.", _none
    ),
    "greater_than_equal": _AT_LEAST,
    "less_than_equal": _AT_MOST,
    "greater_than": _ABOVE,
    "less_than": _BELOW,
    "out_of_range": _range_message,
    "decimal_max_places": _rule(
        FieldErrorCode.TOO_MANY_DECIMALS,
        "{field} can have at most {maxDecimals} decimal places.",
        lambda c: {"maxDecimals": c["decimal_places"]},
    ),
    "string_too_short": _rule(
        FieldErrorCode.TOO_SHORT,
        "{field} must be at least {min} characters.",
        lambda c: {"min": c["min_length"]},
    ),
    "string_too_long": _rule(
        FieldErrorCode.TOO_LONG,
        "{field} must be at most {max} characters.",
        lambda c: {"max": c["max_length"]},
    ),
    "extra_forbidden": _rule(
        FieldErrorCode.UNKNOWN_FIELD, "{field} is not an accepted field.", _none
    ),
    "enum": _one_of,
    "literal_error": _one_of,
    "json_invalid": _rule(
        FieldErrorCode.MALFORMED_JSON, "The request body is not valid JSON.", _none
    ),
    "model_attributes_type": _rule(
        FieldErrorCode.INVALID_FORMAT, "{field} must be a JSON object.", _none
    ),
    "dict_type": _rule(FieldErrorCode.INVALID_FORMAT, "{field} must be a JSON object.", _none),
}


def _location_and_field(loc: Sequence[Any]) -> tuple[FieldLocation, str]:
    if not loc:
        return "body", BODY
    location = _LOCATIONS.get(str(loc[0]), "body")
    if location == "body" and len(loc) > 1 and isinstance(loc[1], int) and len(loc) == 2:
        return "body", BODY  # json_invalid reports ("body", <character position>)
    path = [str(part) for part in loc[1:]]
    return location, ".".join(path) or BODY


def _issue(error: Mapping[str, Any]) -> FieldIssue:
    location, field = _location_and_field(error.get("loc", ()))
    error_type = str(error.get("type", ""))
    rule = RULES.get(error_type)
    if rule is not None:
        try:
            code, message, context = rule(field, dict(error.get("ctx") or {}))
            return FieldIssue(field, location, code, message, context)
        except (KeyError, ValueError):
            pass  # context missing what the template needs: fall through to the generic answer
    logger.warning(
        "unmapped_validation_error",
        extra={"fields": {"type": error_type, "location": location, "field": field}},
    )
    return FieldIssue(
        field, location, FieldErrorCode.INVALID_VALUE, f"{_subject(field)} is invalid."
    )


def field_errors_from(errors: Sequence[Mapping[str, Any]]) -> list[FieldIssue]:
    """One field error per (location, field): the first problem Pydantic reported for it."""
    seen: dict[tuple[str, str], FieldIssue] = {}
    for error in errors:
        issue = _issue(error)
        seen.setdefault((issue.location, issue.field), issue)
    return list(seen.values())


def summary_message(issues: Sequence[FieldIssue]) -> str:
    """Top-level message of a VALIDATION_FAILED response."""
    if len(issues) == 1 and issues[0].code is FieldErrorCode.MALFORMED_JSON:
        return issues[0].message
    if len(issues) == 1:
        return "1 field is invalid."
    return f"{len(issues)} fields are invalid."
