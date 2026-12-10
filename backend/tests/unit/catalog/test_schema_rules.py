import pytest

from apps.catalog.rules import (
    CatalogRuleError,
    validate_attribute_schema,
    validate_option_schema,
)

VALID_ATTRIBUTES = [
    {
        "code": "material",
        "label": "Material",
        "type": "text",
        "choices": [],
        "required": True,
    },
    {
        "code": "finish",
        "label": "Finish",
        "type": "choice",
        "choices": ["Matte", "Gloss"],
        "required": False,
    },
    {
        "code": "grams",
        "label": "Grams",
        "type": "number",
        "choices": [],
        "required": False,
    },
    {
        "code": "reversible",
        "label": "Reversible",
        "type": "boolean",
        "choices": [],
        "required": False,
    },
]

VALID_OPTIONS = [
    {
        "code": "size",
        "label": "Size",
        "values": [
            {"code": "IND", "label": "Individual", "width_cm": 110, "height_cm": 160},
            {"code": "MAX", "label": "Maxi", "width_cm": 175, "height_cm": 160},
        ],
    }
]


def test_a_valid_attribute_schema_passes():
    validate_attribute_schema(VALID_ATTRIBUTES)


def test_an_empty_attribute_schema_passes():
    validate_attribute_schema([])


def test_a_valid_option_schema_passes():
    validate_option_schema(VALID_OPTIONS)


def test_a_category_without_options_passes():
    validate_option_schema([])


@pytest.mark.parametrize(
    ("broken", "needle"),
    [
        ("not a list", "attribute schema"),
        ([{"code": "material"}], "material"),
        (
            [
                {
                    "code": "material",
                    "label": "Material",
                    "type": "string",
                    "choices": [],
                    "required": True,
                }
            ],
            "material",
        ),
        (
            [
                {
                    "code": "material",
                    "label": "Material",
                    "type": ["text"],
                    "choices": [],
                    "required": True,
                }
            ],
            "material",
        ),
        (
            [
                {
                    "code": "finish",
                    "label": "Finish",
                    "type": "choice",
                    "choices": [],
                    "required": False,
                }
            ],
            "finish",
        ),
        (
            [
                {
                    "code": "material",
                    "label": "Material",
                    "type": "text",
                    "choices": [],
                    "required": "yes",
                }
            ],
            "material",
        ),
        (
            [
                {
                    "code": "material",
                    "label": "Material",
                    "type": "text",
                    "choices": [],
                    "required": True,
                },
                {
                    "code": "material",
                    "label": "Material again",
                    "type": "text",
                    "choices": [],
                    "required": True,
                },
            ],
            "material",
        ),
    ],
)
def test_a_malformed_attribute_entry_is_rejected_naming_the_entry(broken, needle):
    with pytest.raises(CatalogRuleError) as error:
        validate_attribute_schema(broken)

    assert needle in str(error.value)


@pytest.mark.parametrize(
    ("broken", "needle"),
    [
        ("not a list", "option schema"),
        ([{"code": "size"}], "size"),
        ([{"code": "size", "label": "Size", "values": []}], "size"),
        (
            [
                {
                    "code": "size",
                    "label": "Size",
                    "values": [{"code": "IND", "label": "Individual", "width_cm": 110}],
                }
            ],
            "IND",
        ),
        (
            [
                {
                    "code": "size",
                    "label": "Size",
                    "values": [
                        {
                            "code": "IND",
                            "label": "Individual",
                            "width_cm": 0,
                            "height_cm": 160,
                        }
                    ],
                }
            ],
            "IND",
        ),
        (
            [
                {
                    "code": "size",
                    "label": "Size",
                    "values": [
                        {
                            "code": "IND",
                            "label": "Individual",
                            "width_cm": 110,
                            "height_cm": 160,
                        },
                        {
                            "code": "IND",
                            "label": "Individual again",
                            "width_cm": 120,
                            "height_cm": 160,
                        },
                    ],
                }
            ],
            "IND",
        ),
        (
            [
                {
                    "code": "color",
                    "label": "Color",
                    "values": [
                        {"code": "RED", "label": "Red", "width_cm": 10},
                    ],
                }
            ],
            "RED",
        ),
        (
            [
                {
                    "code": "size",
                    "label": "Size",
                    "values": [
                        {
                            "code": "IND",
                            "label": "Individual",
                            "width_cm": 110,
                            "height_cm": 160,
                        },
                    ],
                },
                {
                    "code": "size",
                    "label": "Size again",
                    "values": [
                        {
                            "code": "MAX",
                            "label": "Maxi",
                            "width_cm": 175,
                            "height_cm": 160,
                        }
                    ],
                },
            ],
            "size",
        ),
    ],
)
def test_a_malformed_option_entry_is_rejected_naming_the_entry(broken, needle):
    with pytest.raises(CatalogRuleError) as error:
        validate_option_schema(broken)

    assert needle in str(error.value)


def test_a_size_label_may_be_approximate():
    validate_option_schema(
        [
            {
                "code": "size",
                "label": "Size",
                "values": [
                    {
                        "code": "FIG-80",
                        "label": "aprox. 80 cm",
                        "width_cm": 80,
                        "height_cm": 80,
                    }
                ],
            }
        ]
    )


def test_a_non_size_option_needs_no_dimensions():
    validate_option_schema(
        [
            {
                "code": "color",
                "label": "Color",
                "values": [{"code": "RED", "label": "Red"}],
            }
        ]
    )


def presentation_option(*values):
    return [{"code": "presentation", "label": "Presentation", "values": list(values)}]


def test_a_presentation_option_with_positive_pieces_passes():
    validate_option_schema(
        presentation_option(
            {"code": "PZA", "label": "Piece", "pieces": 1},
            {"code": "MDC", "label": "Half dozen", "pieces": 6},
            {"code": "DOC", "label": "Dozen", "pieces": 12},
        )
    )


@pytest.mark.parametrize(
    "pieces",
    [None, 0, -1, 1.5, "6", True, False],
)
def test_a_presentation_value_needs_a_positive_integer_pieces(pieces):
    value = {"code": "MDC", "label": "Half dozen"}
    if pieces is not None:
        value["pieces"] = pieces

    with pytest.raises(CatalogRuleError) as error:
        validate_option_schema(presentation_option(value))

    assert "pieces" in str(error.value)


def test_a_non_presentation_value_rejects_pieces():
    with pytest.raises(CatalogRuleError) as error:
        validate_option_schema(
            [
                {
                    "code": "color",
                    "label": "Color",
                    "values": [{"code": "RED", "label": "Red", "pieces": 6}],
                }
            ]
        )

    assert "pieces" in str(error.value)


def test_pza_must_mean_one_piece():
    with pytest.raises(CatalogRuleError) as error:
        validate_option_schema(presentation_option({"code": "PZA", "label": "Piece", "pieces": 6}))

    assert "PZA" in str(error.value)


def test_mix_may_appear_in_one_option_other_than_presentation():
    validate_option_schema(
        [
            *presentation_option({"code": "PZA", "label": "Piece", "pieces": 1}),
            {
                "code": "character",
                "label": "Character",
                "values": [
                    {"code": "TANJIRO", "label": "Tanjiro"},
                    {"code": "MIX", "label": "Assorted"},
                ],
            },
        ]
    )


def test_mix_in_two_options_other_than_presentation_is_rejected():
    with pytest.raises(CatalogRuleError) as error:
        validate_option_schema(
            [
                *presentation_option({"code": "DOC", "label": "Dozen", "pieces": 12}),
                {
                    "code": "character",
                    "label": "Character",
                    "values": [{"code": "MIX", "label": "Assorted"}],
                },
                {
                    "code": "color",
                    "label": "Color",
                    "values": [{"code": "MIX", "label": "Assorted"}],
                },
            ]
        )

    assert "MIX" in str(error.value)


def test_mix_cannot_be_a_presentation_value():
    with pytest.raises(CatalogRuleError) as error:
        validate_option_schema(
            presentation_option({"code": "MIX", "label": "Assorted", "pieces": 6})
        )

    assert "MIX" in str(error.value)
