from collections.abc import MutableMapping
from dataclasses import dataclass, field
from fnmatch import filter as pattern_filter
from typing import MutableMapping


@dataclass
class SdgData(MutableMapping):
    """
    A mutable mapping (dict like) container that holds all variables loaded
    from a dataset (often multiple excel files) and the indicators
    computed from them.

    Notes
    -----
    The interoperation between variables and indicators
    computed from them is still under development.

    Some open questions are:
        - Should the indicators be computed at initialization or on-demand?
        - Should the mapping protocols cover both dataset and indicators
          in this class?
        - Should we support multiple datasets formats?
          Only Xarray is planed for now, given its funcionalities to handle
          multi-dimensional data and its integration with Pint for
          units aware computations.
    """

    data: MutableMapping = field(
        default_factory=dict
    )  # these are the arguments necessary to create an instance of the class SdgData
    indicators: MutableMapping = field(
        default_factory=dict
    )  # these are the arguments necessary to create an instance of the class SdgData

    """
    from here below, everything works as a dictionary
    """

    def __contains__(self, key):
        # check if data contains one variable (use: "string" in data = False) protocol: in
        # When cheking if a variable is in our class, should we look just at data our also at indicators?
        return key in self.data

    def __delitem__(self, key):
        # (use: del data["test"]) protocol: del
        del self.data[key]

    def __getitem__(self, key):
        # returns one item in the dataset. protocol: ["key"]
        return self.data[key]

    def __iter__(self):
        # make the object iterable (for). protocol: for "key" in object
        return iter(self.data)

    def __len__(self):
        # protocol: len
        return len(self.data)

    def __setitem__(self, key, value):
        # create a new item (key and value inside a dict). protocol: = (e.i: test_object["population"] = 0)
        self.data[key] = value

    """
    up to here, we made everything work as a dict. 
    below here, are the personalized methods for our tool
    """

    def search_var(self, name: str = None, pattern: str = None):
        """Search for variable names (keys) in this container

        Parameters
        ----------
        name : str, optional
            Checks for variable names that contains `name`, by default None
        pattern : str, optional
            Checks for variable names that match `pattern`. This method provides
            support for Unix shell-style wildcards (like `*`, `?`, `[seq]`
            and `[!seq]`), which are not the same as regular expressions,
            by default None

        Yields
        ------
        str
            Any variable name(s) that match the methods above
        """
        # TODO: Provide a method to filter keys with regex for advanced users
        # TODO: Avoid repetition
        if name is not None:
            yield from filter(lambda key: name in key, self.keys())
        if pattern is not None:
            # fnmatch is more robust for searching
            # e.i, can check a word in the begin of the variable name
            yield from pattern_filter(self.keys(), pattern)

    def report_missing(self):
        """Report missing data in the dataset"""
        for indicator in self.indicators.values():
            missing = indicator.missing_variables(self.data)
            if missing:
                print("'{}': {}".format(indicator.name, missing))
