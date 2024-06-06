"""Set the data structure used across the package."""

from __future__ import annotations

from collections.abc import MutableMapping
from dataclasses import dataclass, field
from fnmatch import filter as pattern_filter


@dataclass
class SdgData(MutableMapping):
    """
    A mutable mapping (dict like) container that holds all variables.

    The dataset containing the variables is often loaded from excel files,
    and the indicators are computed from them.

    Parameters
    ----------
    data : MutableMapping, optional
        A dictionary-like object that holds the variables.
    indicators : MutableMapping, optional
        A dictionary-like object that holds the indicators.

    Notes
    -----
    The coupling between variables and indicators computed from them is still
    under development.

    Some open questions are:
        - Should the indicators be computed at initialization or on-demand?
        - Should the mapping protocols cover both dataset and indicators
          in this class?
        - Should we support multiple datasets formats?
          Only Xarray is planned for now, given its functionalities to handle
          multi-dimensional data and its integration with Pint for
          units aware computations.
    """

    data: MutableMapping = field(default_factory=dict)
    indicators: MutableMapping = field(default_factory=dict)

    def __contains__(self, key):
        """Delegate the `in` operator to the `data` attribute."""
        return key in self.data

    def __delitem__(self, key):
        """Delegate the `del` operator to the `data` attribute."""
        del self.data[key]

    def __getitem__(self, key):
        """Delegate the `[]` operator to the `data` attribute."""
        return self.data[key]

    def __iter__(self):
        """Delegate the `for` operator to the `data` attribute."""
        return iter(self.data)

    def __len__(self):
        """Delegate the `len` operator to the `data` attribute."""
        return len(self.data)

    def __setitem__(self, key, value):
        """Delegate the `[]` operator to the `data` attribute."""
        self.data[key] = value

    def search_var(self, name: str | None = None, pattern: str | None = None):
        """Search for variable names (keys) in this container.

        Parameters
        ----------
        name : str, optional
            Checks for variable names that contains `name`, by default None
        pattern : str, optional
            Checks for variable names that match `pattern`. This method
            supports Unix shell-style wildcards (like `*`, `?`, `[seq]`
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
        """Report missing data in the dataset."""
        for indicator in self.indicators.values():
            missing = indicator.missing_variables(self.data)
            if missing:
                print(f"'{indicator.name}': {missing}")
