from functools import partial
from io import StringIO

import pandas as pd
import pytest
import xarray as xr

import sdg_tool as sdg
from sdg_tool.utils.xarray_engine import ReportingToolsBackendEntrypoint


@pytest.fixture
def csv_fake_data():
    return StringIO(
        """Model, Scenario, Region, Variable,   Unit, 2005, 2010
           IMAGE,      SSP,  Reg_0,    Var_0, Unit_0,  0.0,  6.0
           IMAGE,      SSP,  Reg_1,    Var_0, Unit_0,  1.0,  7.0
           IMAGE,      SSP,  Reg_2,    Var_0, Unit_0,  2.0,  8.0
           IMAGE,      SSP,  Reg_0,    Var_1, Unit_1,  3.0,  9.0
           IMAGE,      SSP,  Reg_1,    Var_1, Unit_1,  4.0, 10.0
           IMAGE,      SSP,  Reg_2,    Var_1, Unit_1,  5.0, 11.0
        """
    )


def test_ReportingToolsBackendEntrypoint(csv_fake_data):
    reader = ReportingToolsBackendEntrypoint()
    read_function = partial(pd.read_csv, skipinitialspace=True)

    ds_actual = reader.open_dataset(csv_fake_data, read_function=read_function)

    ds_desired = xr.Dataset(
        coords={
            "Time": [2005, 2010],
            "Model": ["IMAGE"],
            "Scenario": ["SSP"],
            "Region": ["Reg_0", "Reg_1", "Reg_2"],
        }
    )
    ds_desired["Var_0"] = xr.DataArray(
        [[[[0.0, 1.0, 2.0]]], [[[6.0, 7.0, 8.0]]]], coords=ds_desired.coords
    )
    ds_desired["Var_0"].attrs["units"] = "Unit_0"
    ds_desired["Var_0"].attrs["definition"] = None

    ds_desired["Var_1"] = xr.DataArray(
        [[[[3.0, 4.0, 5.0]]], [[[9.0, 10.0, 11.0]]]], coords=ds_desired.coords
    )
    ds_desired["Var_1"].attrs["units"] = "Unit_1"
    ds_desired["Var_1"].attrs["definition"] = None

    xr.testing.assert_identical(ds_actual, ds_desired)


@pytest.fixture
def mapped_fake_data():
    return {
        "Agricultural Demand": None,
        "Agricultural Demand|Crops": None,
        "Agricultural Demand|Crops|Energy": None,
    }


def test_SdgData(mapped_fake_data):
    data = sdg.data.SdgData(data=mapped_fake_data)

    assert len(data) == len(mapped_fake_data)
