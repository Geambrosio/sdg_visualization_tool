from __future__ import annotations

from fnmatch import filter as pattern_filter
from typing import TYPE_CHECKING

import xarray as xr

if TYPE_CHECKING:
    import pandas as pd


@xr.register_dataset_accessor("sdg")
class SdgDataset:
    """An accessor with extra utilities for :obj:`xarray.Dataset`."""

    def __init__(self, data_set: xr.Dataset):
        self._data_set = data_set

    def search_var(
        self, name: str | None = None, pattern: str | None = None
    ) -> set[str]:
        """Search for variable names (keys) in this dataset.

        Parameters
        ----------
        name : str, optional
            Checks for variable names that contains `name`, by default None
        pattern : str, optional
            Checks for variable names that match `pattern`. This method
            supports Unix shell-style wildcards (like `*`, `?`, `[seq]`
            and `[!seq]`), which are not the same as regular expressions,
            by default None

        Returns
        -------
        set[str]
            Any variable name(s) that match the methods above
        """
        result: set[str] = set()
        if name:
            result.update(
                key for key in map(str, self._data_set.data_vars) if name in key
            )
        if pattern:
            result.update(pattern_filter(self._data_set.data_vars, pattern))
        return result


@xr.register_dataarray_accessor("sdg")
class SdgDataArray:
    """An accessor with extra utilities for :obj:`xarray.DataArray`."""

    def __init__(self, data_array):
        self._data_array = data_array

    def to_dataframe(self) -> pd.DataFrame:
        """Convert this DataArray to a pandas DataFrame.

        Returns
        -------
        pd.DataFrame
            The converted DataFrame
        """
        df = self._data_array.to_dataset(dim="Time").to_dataframe().reset_index()
        unit_location = len(df.columns) - len(self._data_array.Time)
        df.insert(
            loc=unit_location,
            column="Unit",
            value=self._data_array.attrs.get("unit", ""),
        )
        return df
