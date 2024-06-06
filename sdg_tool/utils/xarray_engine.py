from functools import partial
from os.path import splitext

from pandas import read_excel
from xarray.backends import BackendEntrypoint
from xarray.backends.common import _normalize_path

import numpy as np


class ReportingToolsBackendEntrypoint(BackendEntrypoint):
    """Add a new backend for read support to Xarray named "reporting-tool".

    It is designed to handle excel files from the Reporting Tool.
    Using this backend, the files can be loaded with default methods from Xarray,
    like:
        - xarray.load_dataset
        - xarray.open_dataset
        - xarray.open_mfdataset

    See: https://xarray.pydata.org/en/stable/internals/how-to-add-new-backend.html

    Notes
    -----
    This engine is applied as default for the file format `.xlsx`, so there
    is no need to specify it at runtime.

    Examples
    --------
    >>> xarray.load_dataset("SSP1.xlsx")
    >>> xarray.open_dataset("SSP1.xlsx")
    >>> xarray.open_mfdataset(["SSP1.xlsx", "SSP2.xlsx", "SSP3.xlsx"])

    """

    def open_dataset(
        self, filename_or_obj, *, drop_variables=None, read_function=None
    ):
        filename_or_obj = _normalize_path(filename_or_obj)
        if read_function is None:
            read_function = partial(read_excel, sheet_name="data")
        df = read_function(filename_or_obj)

        if "SDG" in df.columns:
            del df["SDG"]

        df.columns = df.columns.astype(str)

        ds = (
            df.pivot_table(
                index="Model Scenario Region Variable".split())
            .to_xarray()
            .to_array("Time")
            .to_dataset("Variable")
        )

        try:
            details = read_excel(
                filename_or_obj,
                sheet_name="variable_definitions_Full",
                index_col=2,
            )
        except Exception:
            details = None

        if drop_variables is not None:
            ds = ds.drop(drop_variables)

        for key, da in ds.data_vars.items():
            try:
                units = details["Unit"][key]
                definition = details["Definition"][key]
            except Exception:
                units = self._get_unit(df, key)
                definition = None
            da.attrs["units"] = units
            da.attrs["definition"] = definition

        ds = ds.assign_coords(Time=ds.Time.astype(int))

        return ds

    def _get_unit(self, df, var_name):
        units = df["Unit"][df["Variable"] == var_name].unique()

        if len(units) != 1:
            raise ValueError(f"There is more than one unit for {var_name}")

        # object units is expected to be a list of one element,
        # so we select the first item in the list
        return units[0]

    def guess_can_open(self, filename_or_obj):
        """Call internally by xarray to check if this engine can be used
        to load a file when engine is not provided as argument.
        """
        try:
            _, ext = splitext(filename_or_obj)
        except TypeError:
            return False
        return ext in {".xlsx"}
