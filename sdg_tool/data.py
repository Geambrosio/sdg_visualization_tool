from collections.abc import MutableMapping
from dataclasses import dataclass, field
from fnmatch import filter
from typing import MutableMapping


@dataclass
class SdgData(MutableMapping):
    """
    Use the class Data to read and compile multiple reporting tool files into one xarray Dataset
    """

    data: MutableMapping = field(default_factory=dict)
    indicators: MutableMapping = field(default_factory=dict)

    """
    from here below, everything works as a dictionary
    """

    def __contains__(
        self, key
    ):  # check if data contains one variable (use: "string" in data = False) protocol: in
        return key in self.data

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

    def search_var(self, pattern: str) -> list:
        """Search a variable name (key) in the dataset according to the provided pattern.
        * matches everything
        ? matches any single character
        [seq] matches any character in seq
        [!seq] matches any character not in seq
        """
        if pattern is not None:
            # fnmatch is more robust for searching, e.i can check a word in the begin of the variable name
            return filter(self, pattern)
