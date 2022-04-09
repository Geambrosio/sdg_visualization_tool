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

    def __contains__(self, key):
        return key in self.data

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
