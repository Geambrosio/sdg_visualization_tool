import pytest
import pint

import sdg_tool.utils.pint

@pytest.fixture
def registry():
    return pint.get_application_registry()

def test_kt_dimensionality(registry):
    assert str(registry("kt").dimensionality) == "[mass]"

def test_kt_magnitude(registry):
    assert str(registry("kt").to("kilogram")) == "1000000.0 kilogram"

def test_Mt_dimensionality(registry):
    assert str(registry("Mt").dimensionality) == "[mass]"

def test_Mt_magnitude(registry):
    assert str(registry("Mt").to("kilogram")) == "1000000000.0 kilogram"
