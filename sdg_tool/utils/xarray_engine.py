from __future__ import annotations

from functools import partial
from os.path import splitext

from pandas import DataFrame, read_excel
from xarray.backends import BackendEntrypoint
from xarray.backends.common import _normalize_path


def get_units(df: DataFrame) -> dict[str, str]:
    if "Variable" in df.columns and "Unit" in df.columns:
        variable_unit_dict = {}
        for variable, group in df.groupby("Variable"):
            unique_units = group["Unit"].unique()
            if len(unique_units) == 1:
                variable_unit_dict[variable] = unique_units[0]
            else:
                raise ValueError(f"Variable {variable} has more than one unit.")
        return variable_unit_dict

    raise ValueError("Columns 'Variable' and/or 'Unit' do not exist in the dataframe.")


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

    def open_dataset(self, filename_or_obj, *, drop_variables=None, read_function=None):
        filename_or_obj = _normalize_path(filename_or_obj)
        if read_function is None:
            read_function = partial(read_excel, sheet_name="data")
        df = read_function(filename_or_obj)
        units_mapping = get_units(df)

        if "SDG" in df.columns:
            del df["SDG"]
        if "Unit" in df.columns:
            del df["Unit"]

        df.columns = df.columns.astype(str)

        ds = (
            df.pivot_table(index="Model Scenario Region Variable".split())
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
                units = units_mapping.get(key, None)
                definition = None
            da.attrs["units"] = units
            da.attrs["definition"] = definition

        ds = ds.assign_coords(Time=ds.Time.astype(int))

        return ds

    def guess_can_open(self, filename_or_obj):
        """Call internally by xarray to check if this engine can be used
        to load a file when engine is not provided as argument.
        """
        try:
            _, ext = splitext(filename_or_obj)
        except TypeError:
            return False
        return ext in {".xlsx"}
