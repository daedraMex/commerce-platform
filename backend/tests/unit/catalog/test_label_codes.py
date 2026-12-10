import pytest

from apps.catalog.rules import (
    LABEL_CODE_ALPHABET,
    LABEL_CODE_LENGTH,
    generate_label_code,
    is_piece_variant,
    is_valid_label_code,
)

# The alphabet from ADR-0035: A-Z without O, I, S, B and Z, plus 2-9.
EXPECTED_ALPHABET = set("ACDEFGHJKLMNPQRTUVWXY23456789")


def test_the_label_code_alphabet_has_the_29_symbols_of_the_adr():
    assert len(LABEL_CODE_ALPHABET) == 29
    assert set(LABEL_CODE_ALPHABET) == EXPECTED_ALPHABET


@pytest.mark.parametrize("symbol", ["O", "I", "S", "B", "Z", "0", "1"])
def test_the_label_code_alphabet_leaves_out_lookalike_symbols(symbol):
    assert symbol not in LABEL_CODE_ALPHABET


def test_a_generated_label_code_is_four_uppercase_alphabet_symbols():
    assert LABEL_CODE_LENGTH == 4
    for _ in range(200):
        code = generate_label_code()
        assert len(code) == LABEL_CODE_LENGTH
        assert set(code) <= EXPECTED_ALPHABET


def test_generate_label_code_uses_the_injected_symbol_chooser():
    symbols = iter("ACDE")

    assert generate_label_code(lambda alphabet: next(symbols)) == "ACDE"


@pytest.mark.parametrize("code", ["ACDE", "2345", "A2C4", "WXY9"])
def test_a_valid_label_code_is_four_alphabet_symbols(code):
    assert is_valid_label_code(code)


@pytest.mark.parametrize("code", ["", "ABC", "ABCDE", "abcd", "ABCO", "A1CD", None, 1234])
def test_an_invalid_label_code_is_rejected(code):
    assert not is_valid_label_code(code)


def test_a_variant_without_a_presentation_option_is_a_piece():
    assert is_piece_variant({}, [])


def test_a_presentation_variant_is_a_piece_only_when_it_is_pza():
    schema = [
        {
            "code": "presentation",
            "label": "Presentation",
            "values": [
                {"code": "PZA", "label": "Piece", "pieces": 1},
                {"code": "MDC", "label": "Half dozen", "pieces": 6},
            ],
        }
    ]

    assert is_piece_variant({"presentation": "PZA"}, schema)
    assert not is_piece_variant({"presentation": "MDC"}, schema)
