import pytest
import sdg_tool.indicators


def test_sdg_parameters_number():
    parameter = sdg_tool.indicators.SdgParameters(number="2.c.1")
    assert parameter.goal_target == "2.c"
    assert parameter.sdg == "2"
