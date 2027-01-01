"""Catalog rules as pure functions.

Pure Python: no Django, DRF or infrastructure imports belong here (ADR-0024).
"""

import re
import secrets
import unicodedata
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from itertools import product
from urllib.parse import urlparse

ATTRIBUTE_TYPES = frozenset({"text", "number", "boolean", "choice"})
SIZE_OPTION_CODE = "size"
PRESENTATION_OPTION_CODE = "presentation"
MIX_VALUE_CODE = "MIX"
PIECE_PRESENTATION_CODE = "PZA"
SLUG_MAX_LENGTH = 100
SKU_MAX_LENGTH = 100

# ADR-0035: A-Z without O, I, S, B and Z, plus 2-9. The QR writes the code uppercased.
LABEL_CODE_ALPHABET = "ACDEFGHJKLMNPQRTUVWXY23456789"
LABEL_CODE_LENGTH = 4
KEYCHAIN_TAG_LABEL_FORMAT = "keychain_tag"

_SLUG_SEPARATOR = re.compile(r"[^a-z0-9]+")
_BRAND_COLOR = re.compile(r"^#[0-9a-f]{6}$")


class CatalogRuleError(ValueError):
    """A catalog rule rejected a value."""


def validate_brand_colors(value) -> None:
    """Accept brand colors as an object of role tokens to lowercase #rrggbb values."""
    if not isinstance(value, Mapping):
        raise CatalogRuleError("The brand colors must be an object keyed by color role.")
    for role, color in value.items():
        if not isinstance(role, str) or not role.strip():
            raise CatalogRuleError("Every brand color role must be a non-empty token.")
        if not isinstance(color, str) or _BRAND_COLOR.fullmatch(color) is None:
            raise CatalogRuleError(
                f"The brand color for '{role}' must be a lowercase six-digit hex color."
            )


def validate_https_url(value, *, label="URL") -> None:
    """Accept only an absolute https:// URL."""
    if not isinstance(value, str) or not value.strip() or any(ch.isspace() for ch in value):
        raise CatalogRuleError(f"The {label} must be an absolute https:// URL.")
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.netloc:
        raise CatalogRuleError(f"The {label} must be an absolute https:// URL.")


def is_reserved_section_slug(slug: str) -> bool:
    """The product route segment 'p' can never name a section."""
    return str(slug).strip().casefold() == "p"


def _capitalized(value):
    return value[:1].upper() + value[1:]


def _entry_name(index, entry, kind, key):
    code = entry.get(key) if isinstance(entry, Mapping) else None
    if isinstance(code, str) and code:
        return f"{kind} {index} (code='{code}')"
    return f"{kind} {index}"


def _require_string(entry, key, name):
    value = entry.get(key)
    if not isinstance(value, str) or not value.strip():
        raise CatalogRuleError(f"{_capitalized(name)} needs a non-empty '{key}'.")
    return value


def _positive_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def _positive_integer(value):
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def validate_attribute_schema(schema) -> None:
    """Reject an attribute schema that does not match ADR-0024's format."""
    if not isinstance(schema, list):
        raise CatalogRuleError("The attribute schema must be a list.")

    seen_codes = set()
    for index, entry in enumerate(schema):
        name = _entry_name(index, entry, "attribute", "code")
        if not isinstance(entry, Mapping):
            raise CatalogRuleError(f"Attribute {index} must be an object.")

        for key in ("code", "label", "type", "choices", "required"):
            if key not in entry:
                raise CatalogRuleError(f"{_capitalized(name)} is missing '{key}'.")

        code = _require_string(entry, "code", name)
        if code in seen_codes:
            raise CatalogRuleError(f"Attribute {index} repeats the code '{code}'.")
        seen_codes.add(code)
        _require_string(entry, "label", name)

        attribute_type = entry["type"]
        if not isinstance(attribute_type, str) or attribute_type not in ATTRIBUTE_TYPES:
            raise CatalogRuleError(f"{_capitalized(name)} has the unknown type '{attribute_type}'.")

        choices = entry["choices"]
        if not isinstance(choices, list):
            raise CatalogRuleError(f"{_capitalized(name)} needs a list of 'choices'.")
        if attribute_type == "choice" and not choices:
            raise CatalogRuleError(f"{_capitalized(name)} of type choice needs choices.")
        if any(not isinstance(choice, str) or not choice.strip() for choice in choices):
            raise CatalogRuleError(f"{_capitalized(name)} has an empty or non-text choice.")

        if not isinstance(entry["required"], bool):
            raise CatalogRuleError(f"{_capitalized(name)} needs a boolean 'required'.")


def validate_option_schema(schema) -> None:
    """Reject an option schema that does not match ADR-0024's format.

    Size dimensions are the value's bounding box and may be approximate.
    """
    if not isinstance(schema, list):
        raise CatalogRuleError("The option schema must be a list.")

    seen_codes = set()
    mix_options = []
    for index, entry in enumerate(schema):
        name = _entry_name(index, entry, "option", "code")
        if not isinstance(entry, Mapping):
            raise CatalogRuleError(f"Option {index} must be an object.")

        for key in ("code", "label", "values"):
            if key not in entry:
                raise CatalogRuleError(f"{_capitalized(name)} is missing '{key}'.")

        code = _require_string(entry, "code", name)
        if code in seen_codes:
            raise CatalogRuleError(f"Option {index} repeats the code '{code}'.")
        seen_codes.add(code)
        _require_string(entry, "label", name)

        values = entry["values"]
        if not isinstance(values, list) or not values:
            raise CatalogRuleError(f"{_capitalized(name)} needs a non-empty list of 'values'.")

        # ADR-0024 has no size flag; Phase 4 categories call their size option "size".
        is_size = code.strip().lower() == SIZE_OPTION_CODE
        is_presentation = code.strip().lower() == PRESENTATION_OPTION_CODE
        seen_value_codes = set()
        for value_index, value in enumerate(values):
            value_name = _entry_name(value_index, value, f"value of option '{code}'", "code")
            if not isinstance(value, Mapping):
                raise CatalogRuleError(f"{_capitalized(value_name)} must be an object.")

            for key in ("code", "label"):
                if key not in value:
                    raise CatalogRuleError(f"{_capitalized(value_name)} is missing '{key}'.")

            value_code = _require_string(value, "code", value_name)
            if value_code in seen_value_codes:
                raise CatalogRuleError(
                    f"{_capitalized(value_name)} repeats the code '{value_code}'."
                )
            seen_value_codes.add(value_code)
            _require_string(value, "label", value_name)
            normalized_value_code = value_code.strip().upper()

            if is_presentation:
                if normalized_value_code == MIX_VALUE_CODE:
                    raise CatalogRuleError(
                        f"{_capitalized(value_name)} cannot be the reserved MIX value."
                    )
                if "pieces" not in value:
                    raise CatalogRuleError(f"{_capitalized(value_name)} is missing 'pieces'.")
                if not _positive_integer(value["pieces"]):
                    raise CatalogRuleError(
                        f"{_capitalized(value_name)} needs a positive integer 'pieces'."
                    )
                if normalized_value_code == PIECE_PRESENTATION_CODE and value["pieces"] != 1:
                    raise CatalogRuleError(
                        f"{_capitalized(value_name)} is PZA and must hold exactly one piece."
                    )
            elif "pieces" in value:
                raise CatalogRuleError(
                    f"{_capitalized(value_name)} has 'pieces' but option '{code}' "
                    f"is not a presentation."
                )

            if is_size:
                for dimension in ("width_cm", "height_cm"):
                    if dimension not in value:
                        raise CatalogRuleError(
                            f"{_capitalized(value_name)} is missing '{dimension}'."
                        )
                    if not _positive_number(value[dimension]):
                        raise CatalogRuleError(
                            f"{_capitalized(value_name)} needs a positive '{dimension}'."
                        )
            else:
                for dimension in ("width_cm", "height_cm"):
                    if dimension in value:
                        raise CatalogRuleError(
                            f"{_capitalized(value_name)} has a '{dimension}' but "
                            f"option '{code}' is not a size."
                        )

        if not is_presentation and any(
            value_entry.get("code", "").strip().upper() == MIX_VALUE_CODE
            for value_entry in values
            if isinstance(value_entry, Mapping)
        ):
            mix_options.append(code)

    if len(mix_options) > 1:
        listed = ", ".join(f"'{code}'" for code in mix_options)
        raise CatalogRuleError(
            f"The MIX value may appear in at most one option other than presentation; "
            f"found it in {listed}."
        )


def sku_suffixes(option_schema) -> frozenset[str]:
    """Every SKU suffix a category can generate, including "" when it has no options."""
    values_by_option = [[value["code"] for value in option["values"]] for option in option_schema]
    if not values_by_option:
        return frozenset({""})
    return frozenset("-".join(combination) for combination in product(*values_by_option))


@dataclass(frozen=True, slots=True)
class OtherCategory:
    name: str
    sku_code: str
    option_schema: Sequence[Mapping[str, object]]


@dataclass(frozen=True, slots=True)
class SkuConflict:
    category: str
    codes: tuple[str, ...]


def find_sku_conflicts(
    *, sku_code: str, option_schema, others: Iterable[OtherCategory]
) -> tuple[SkuConflict, ...]:
    """Report other categories with the same SKU code that can generate the same suffix."""
    own_suffixes = sku_suffixes(option_schema)
    conflicts = []
    normalised_code = sku_code.strip().upper()
    for other in others:
        if other.sku_code.strip().upper() != normalised_code:
            continue
        shared = own_suffixes & sku_suffixes(other.option_schema)
        if shared:
            conflicts.append(SkuConflict(category=other.name, codes=tuple(sorted(shared))))
    return tuple(conflicts)


def slugify(name: str) -> str:
    """Lowercase a name, strip its accents and join its words with single hyphens."""
    decomposed = unicodedata.normalize("NFKD", name)
    without_accents = decomposed.encode("ascii", "ignore").decode("ascii").lower()
    slug = _SLUG_SEPARATOR.sub("-", without_accents).strip("-")
    return slug[:SLUG_MAX_LENGTH].rstrip("-")


def format_design_number(number: int) -> str:
    """Show a design number with the five digits that its SKUs use."""
    return f"{int(number):05d}"


def default_product_name(category_name: str, design_name: str | None) -> str:
    """Build the name a product gets before the operator edits it."""
    parts = [part.strip() for part in (category_name, design_name) if part and part.strip()]
    return " ".join(parts)


def validate_product_attributes(
    attributes, attribute_schema: Sequence[Mapping[str, object]]
) -> None:
    """Reject attributes that do not match a category's attribute schema (ADR-0024)."""
    if not isinstance(attributes, Mapping):
        raise CatalogRuleError("The product attributes must be an object keyed by code.")

    schema_by_code = {entry["code"]: entry for entry in attribute_schema}
    unknown = sorted(set(attributes) - set(schema_by_code))
    if unknown:
        raise CatalogRuleError(f"Unknown attribute '{unknown[0]}'.")

    for entry in attribute_schema:
        code = entry["code"]
        if code not in attributes or attributes[code] is None:
            if entry["required"]:
                raise CatalogRuleError(f"The product is missing the required attribute '{code}'.")
            continue

        value = attributes[code]
        attribute_type = entry["type"]
        if attribute_type == "text":
            if not isinstance(value, str):
                raise CatalogRuleError(f"The attribute '{code}' must be text.")
            if entry["required"] and not value.strip():
                raise CatalogRuleError(f"The product is missing the required attribute '{code}'.")
        elif attribute_type == "number":
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise CatalogRuleError(f"The attribute '{code}' must be a number.")
        elif attribute_type == "boolean":
            if not isinstance(value, bool):
                raise CatalogRuleError(f"The attribute '{code}' must be true or false.")
        elif attribute_type == "choice":
            if not isinstance(value, str) or value not in entry["choices"]:
                choices = ", ".join(entry["choices"])
                raise CatalogRuleError(f"The attribute '{code}' must be one of: {choices}.")


def validate_option_values(option_values, option_schema: Sequence[Mapping[str, object]]) -> None:
    """Reject variant option values that do not match a category's option schema."""
    if not isinstance(option_values, Mapping):
        raise CatalogRuleError("The variant option values must be an object keyed by option.")

    schema_by_code = {option["code"]: option for option in option_schema}
    unknown = sorted(set(option_values) - set(schema_by_code))
    if unknown:
        raise CatalogRuleError(f"Unknown option '{unknown[0]}'.")

    for option in option_schema:
        code = option["code"]
        if code not in option_values:
            raise CatalogRuleError(f"The variant needs exactly one value for option '{code}'.")

        value = option_values[code]
        if not isinstance(value, str) or not value.strip():
            raise CatalogRuleError(f"The variant needs exactly one value for option '{code}'.")

        valid_codes = {entry["code"] for entry in option["values"]}
        if value not in valid_codes:
            raise CatalogRuleError(f"Unknown value '{value}' for option '{code}'.")

    presentation_value = None
    mix_used = False
    for option in option_schema:
        value = option_values[option["code"]]
        if option["code"].strip().lower() == PRESENTATION_OPTION_CODE:
            presentation_value = value
        elif str(value).strip().upper() == MIX_VALUE_CODE:
            mix_used = True

    if not mix_used:
        return
    if presentation_value is None:
        raise CatalogRuleError("A product without a presentation option never uses the MIX value.")
    if str(presentation_value).strip().upper() == PIECE_PRESENTATION_CODE:
        raise CatalogRuleError("A variant with presentation PZA never uses the MIX value.")


@dataclass(frozen=True, slots=True)
class ActiveProduct:
    name: str
    attributes: Mapping[str, object]


@dataclass(frozen=True, slots=True)
class VariantInUse:
    sku: str
    option_values: Mapping[str, str]


def validate_attribute_schema_change(old_schema, new_schema, active_products) -> None:
    """Reject an attribute schema change that would invalidate an active product."""
    if old_schema == new_schema:
        return

    for active_product in active_products:
        try:
            validate_product_attributes(active_product.attributes or {}, new_schema)
        except CatalogRuleError as error:
            raise CatalogRuleError(
                f"Active product '{active_product.name}' would no longer match the "
                f"attribute schema: {error}"
            ) from error


def _presentation_value_pieces(option_schema) -> dict:
    for option in option_schema or ():
        if not isinstance(option, Mapping):
            continue
        if str(option.get("code", "")).strip().lower() != PRESENTATION_OPTION_CODE:
            continue
        values = {}
        for value in option.get("values", ()):
            if isinstance(value, Mapping) and isinstance(value.get("code"), str):
                values[value["code"]] = value.get("pieces")
        return values
    return {}


def _variant_uses_presentation_value(variant, value_code) -> bool:
    option_values = variant.option_values or {}
    for option_code, option_value in option_values.items():
        if str(option_code).strip().lower() == PRESENTATION_OPTION_CODE:
            return option_value == value_code
    return False


def _validate_presentation_pieces_change(old_schema, new_schema, variants) -> None:
    old_values = _presentation_value_pieces(old_schema)
    new_values = _presentation_value_pieces(new_schema)
    for code, old_pieces in old_values.items():
        if code not in new_values:
            continue
        new_pieces = new_values[code]
        if new_pieces == old_pieces:
            continue
        variant = next(
            (item for item in variants if _variant_uses_presentation_value(item, code)),
            None,
        )
        if variant is None:
            continue
        raise CatalogRuleError(
            f"The pieces of presentation value '{code}' cannot change from {old_pieces} "
            f"to {new_pieces}: variant '{variant.sku}' uses it. Add a new value instead "
            f"(for example 'MED' = {new_pieces})."
        )


def validate_option_schema_change(old_schema, new_schema, variants) -> None:
    """Reject an option schema change that would invalidate a variant's option values."""
    if old_schema == new_schema:
        return

    variants = tuple(variants)
    for variant in variants:
        try:
            validate_option_values(variant.option_values or {}, new_schema)
        except CatalogRuleError as error:
            raise CatalogRuleError(
                f"Variant '{variant.sku}' would no longer match the option schema: {error}"
            ) from error

    _validate_presentation_pieces_change(old_schema, new_schema, variants)


def validate_category_sku_code_change(old_sku_code, new_sku_code, variants) -> None:
    """A category's SKU code is fixed once a variant's SKU was generated from it."""
    old_code = str(old_sku_code).strip().upper()
    new_code = str(new_sku_code).strip().upper()
    if old_code == new_code:
        return

    variant = next(iter(variants), None)
    if variant is not None:
        raise CatalogRuleError(
            f"The category's SKU code cannot change: variant '{variant.sku}' was "
            f"generated with '{old_code}'."
        )


def build_sku(
    sku_code: str,
    design_number: int,
    option_schema: Sequence[Mapping[str, object]],
    option_values: Mapping[str, str],
) -> str:
    """Build a variant SKU: <category code>-<five-digit design number>-<option codes>."""
    parts = [str(sku_code).strip().upper(), format_design_number(design_number)]
    value_codes = []
    for option in option_schema:
        code = option["code"]
        if code not in option_values:
            raise CatalogRuleError(f"The variant needs exactly one value for option '{code}'.")
        value_codes.append(str(option_values[code]).strip().upper())
    if value_codes:
        parts.append("-".join(value_codes))
    return "-".join(parts)


def normalize_sku(sku: str) -> str:
    """Trim a typed SKU and store it uppercase."""
    return (sku or "").strip().upper()


def is_valid_label_code(value) -> bool:
    """Whether ``value`` is a stored (uppercase) label code from ADR-0035's alphabet."""
    return (
        isinstance(value, str)
        and len(value) == LABEL_CODE_LENGTH
        and all(symbol in LABEL_CODE_ALPHABET for symbol in value)
    )


def generate_label_code(choose: Callable[[str], str] = secrets.choice) -> str:
    """Return a new four-symbol label code; the caller enforces global uniqueness."""
    return "".join(choose(LABEL_CODE_ALPHABET) for _ in range(LABEL_CODE_LENGTH))


def is_piece_variant(
    option_values: Mapping[str, str], option_schema: Sequence[Mapping[str, object]]
) -> bool:
    """A variant is a piece unless its presentation option says it is a pack (ADR-0039)."""
    for option in option_schema:
        if option["code"].strip().lower() != PRESENTATION_OPTION_CODE:
            continue
        value = (option_values or {}).get(option["code"])
        return str(value).strip().upper() == PIECE_PRESENTATION_CODE
    return True


def _decimal(value, name):
    if value is None or value == "":
        raise CatalogRuleError(f"A {name} is required.")
    if isinstance(value, bool):
        raise CatalogRuleError(f"The {name} must be a number.")
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError) as error:
        raise CatalogRuleError(f"The {name} must be a number.") from error


def validate_prices(price, compare_at_price, cost) -> None:
    """Apply ADR-0023's price rules to one variant."""
    price_value = _decimal(price, "price")
    if price_value <= 0:
        raise CatalogRuleError("The price must be greater than zero.")

    if compare_at_price is not None and compare_at_price != "":
        compare_value = _decimal(compare_at_price, "compare-at price")
        if compare_value <= price_value:
            raise CatalogRuleError("The compare-at price must be greater than the price.")

    cost_value = _decimal(cost, "cost")
    if cost_value < 0:
        raise CatalogRuleError("The cost must not be negative.")
