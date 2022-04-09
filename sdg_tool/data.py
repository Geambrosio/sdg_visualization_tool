from collections.abc import MutableMapping
from dataclasses import dataclass, field
from fnmatch import filter
from functools import partial
from os.path import splitext
from typing import MutableMapping

from pandas import read_excel
from xarray.backends import BackendEntrypoint
from xarray.backends.common import _normalize_path


class ReportingToolsBackendEntrypoint(BackendEntrypoint):
    def open_dataset(self, filename_or_obj, drop_variables=None, read_function=None):

        filename_or_obj = _normalize_path(filename_or_obj)
        if read_function is None:
            read_function = partial(read_excel, sheet_name="data")
        df = read_function(filename_or_obj)

        ds = (
            df.pivot_table(index="Model Scenario Region Variable".split())
            .to_xarray()
            .to_array("Time")
            .to_dataset("Variable")
        )

        if drop_variables is not None:
            ds = ds.drop(drop_variables)

        for key, da in ds.data_vars.items():
            da.attrs["units"] = self._get_unit(df, key)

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
        try:
            _, ext = splitext(filename_or_obj)
        except TypeError:
            return False
        return ext in {".xlsx"}


@dataclass
class SdgData(MutableMapping):
    """
    Use the class Data to read and compile multiple reporting tool files into one xarray Dataset
    """

    data: MutableMapping
    indicators: MutableMapping = field(default_factory=dict)

    def __contains__(self, key):
        return key in self

    def __delitem__(self, key):
        del self.data[key]

    def __getitem__(self, key):
        return self.data[key]

    def __iter__(self):
        return iter(self.data)

    def __len__(self):
        return len(self.data)

    def __setitem__(self, key, value):
        self.data[key] = value

    def search_var(self, pattern: str) -> list:
        if pattern is not None:
            return filter(self, pattern)
