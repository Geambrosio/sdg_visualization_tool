import pytest

from sdg_tool.indicators import (
    SdgParameters,
    _get_requirements_from_function,
    default_indicators,
)


def test_sdg_parameters_number():
    parameter = SdgParameters(number="2.c.1")
    assert parameter.goal_target == "2.c"
    assert parameter.sdg == "2"


def test_get_requirements_from_function():
    def function(data):
        """Some docstring with
        data["Var 0"] to confuse our function.
        """
        # Comment data["Var 0"]
        result = data["Var 1"] * data["Var 2"]  # Comment data["Var 0"]
        return result / data["Var|3"]

    obtained_requirements = _get_requirements_from_function(function)

    assert obtained_requirements == {"Var 1", "Var 2", "Var|3"}


@pytest.mark.parametrize("name, indicator", default_indicators.items())
def test_required_variables(name, indicator):
    required_variables = _get_requirements_from_function(indicator.equation)
    assert indicator.required_variables == required_variables
