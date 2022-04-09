import fnmatch
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from functools import partial
from typing import MutableMapping

import pandas as pd
import xarray as xr


class IoEngine(ABC):  # later change to xarray-engine
    @abstractmethod  # abstract class, iform how we expect that engine is. Only the method load matters here.
    def load(self, filenames: list) -> MutableMapping:
        pass


class RTtoDataframe(IoEngine):  # load excel dataset to pandas dataframe (RTtoDataframe)

    merge_function = partial(pd.concat)  # pd.concat is used to merge data in pandas
    load_function = partial(pd.read_excel, sheet_name="data")

    def load(self, filenames: list) -> pd.DataFrame:
        return self.merge_function(
            (self._load_and_process(file) for file in filenames)
        )  # for each of these files we cal load_and_process

    def _load_and_process(self, file: str) -> pd.DataFrame:
        return self._post_processing(self.load_function(file))

    def _post_processing(self, df) -> pd.DataFrame:
        df = df.melt(
            id_vars="Model Scenario Region Variable Unit".split(), var_name="Time"
        )
        df["Time"] = df["Time"].astype(int)
        df = df.pivot(index="Model Scenario Region Time".split(), columns="Variable")
        return df["value"]


class RTtoDataset(
    RTtoDataframe
):  # load excel dataset to pandas dataframe (RTtoDataframe) and then to xarray dataset (RTtoDataset)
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


@dataclass  # get functionalities from dataclass (e.i, no need for self_filenames = filenames)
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

    """
    from here below, everything works as a dictionary
    """

    def __contains__(
        self, key
    ):  # check is the data contains one variable (use: "string" in data = False) protocol: in
        return key in self.data.keys()

    def __delitem__(self, key):  # (use: del data["test"]) protocol: del
        del self.data[key]

    def __getitem__(self, key):  # returns one item in the dataset. protocol: ["key"]
        return self.data[key]

    def __iter__(self):  # make the object iterable (for). protocol: for "key" in object
        return iter(self.data)

    def __len__(self):  # protocol: len
        return len(self.data)

    def __setitem__(
        self, key, value
    ):  # create a new item (key and value inside a dict). protocol: = (e.i: test_object["population"] = 0)
        self.data[key] = value

    """
    up to here, we made everything work as a dict. 
    below here, are the personalized methods for our tool
    """

    def search_var(
        self, pattern: str
    ) -> list:  # search a variable (key) in the dataset
        if pattern is not None:
            return fnmatch.filter(
                self, pattern
            )  # fnmatch is more robust for searching, e.i can check a word in the begin of the variable name
            """
            * matches everything
            ? matches any single character
            [seq] matches any character in seq
            [!seq] matches any character not in seq
            """

