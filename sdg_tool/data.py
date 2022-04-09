import fnmatch
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from functools import partial
from typing import MutableMapping

import pandas as pd
import xarray as xr


class IoEngine(ABC):
    @abstractmethod
    def load(self, filenames: list) -> MutableMapping:
        pass


class RTtoDataframe(IoEngine):

    merge_function = partial(pd.concat)
    load_function = partial(pd.read_excel, sheet_name="data")

    def load(self, filenames: list) -> pd.DataFrame:
        return self.merge_function((self._load_and_process(file) for file in filenames))

    def _load_and_process(self, file: str) -> pd.DataFrame:
        return self._post_processing(self.load_function(file))

    def _post_processing(self, df) -> pd.DataFrame:
        df = df.melt(
            id_vars="Model Scenario Region Variable Unit".split(), var_name="Time"
        )
        df["Time"] = df["Time"].astype(int)
        df = df.pivot(index="Model Scenario Region Time".split(), columns="Variable")
        return df["value"]


class RTtoDataset(RTtoDataframe):
    """
    Read the data from one reporting tool file as xarray
    """

    merge_function = partial(xr.merge)

    def _post_processing(self, df) -> xr.Dataset:

        ds = (
            df.pivot_table(index="Model Scenario Region Variable".split())
            .to_xarray()
            .to_array("Time")
            .to_dataset("Variable")
        )

        for key, da in ds.data_vars.items():
            da.attrs["units"] = self._get_unit(df, key)

        return ds.assign_coords(Time=ds.Time.astype(int))

    def _get_unit(self, df, var_name):

        units = df["Unit"][df["Variable"] == var_name].unique()
        # TODO: check Pint library to deal with units and
        # use units as test for the .py file

        if len(units) != 1:
            raise ValueError(f"There is more than one unit for {var_name}")

        # object units is expected to be a list of one element,
        # so we select the first item in the list
        return units[0]


@dataclass
class MultiData:
    """
    Use the class Data to read and compile multiple reporting tool files into one xarray Dataset
    """

    file_names: list = field(default_factory=list)
    io_engine: IoEngine = field(default_factory=RTtoDataset)
    data: MutableMapping = None
    indicators: MutableMapping = None

    def __post_init__(self):
        if self.data is None:
            self.data = self.io_engine.load(self.file_names)
        if self.indicators is None:
            self.indicators = dict()

    def __contains__(self, key):
        return key in self.data.keys()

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
            return fnmatch.filter(self, pattern)
