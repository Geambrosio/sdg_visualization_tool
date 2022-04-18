from dataclasses import dataclass, field
from typing import Callable, MutableMapping, Any
import re
import inspect

from matplotlib.pyplot import subplots
from xarray import DataArray, Dataset

from .data import SdgData


@dataclass
class SdgParameters:
    """A dataclass that describes the SDG parameters

    Parameters
    ----------
    number : str
        The three part code that defines this parameter
    is_indicator : bool
        by default True
    is_main : bool
        by default False

    Examples
    --------

    >>> SdgParameters("2.c.1")
    >>> SdgParameters("15.1.1", False, False)
    >>> SdgParameters(
    ...     number = "15.1.1",
    ...     is_indicator = False,
    ...     is_main = False
    ... )
    """

    number: str
    is_indicator: bool = True
    is_main: bool = False
    goal_target: str = field(init=False, repr=False)
    sdg: str = field(init=False, repr=False)

    def __post_init__(self):
        """Here are included the operations that need to take place
        after the initialization, remember that dataclass handle
        __init__ method automatically
        """
        # TODO: Somehow validate the value provided for number
        #       maybe check if len(splitted) == 3?
        splitted = self.number.split(".")
        self.goal_target = ".".join(splitted[:-1])
        self.sdg = splitted[0]

    def __str__(self) -> str:
        """string representation of this object"""
        return "Original SDG indicator? {}\nIndicator number: {}".format(
            self.is_indicator, self.number
        )


IndicatorEquation = Callable[[MutableMapping], Any]
"""A type alias for indicator's equations,
they are supposed to receive a mutable mapping (SdgData or
xarray.Dataset, for instance), then proceed with some
calculation and return any object that can be attached
to the mutable mapping (array.DataArray, for instance)
"""


@dataclass
class Indicator:
    """A dataclass that describes a given Indicator and indicates
    how to compute and plot it. Units are included thanks to the Python
    package Pint, so they can be checked for consistency at runtime

    Parameters
    ----------
    name : str
        Its name
    units : str
        Its units of measurement
    required_variables : set
        Required variables to compute it
    sdg_parameters : SdgParameters
        SDG parameters attached to it
    equation : IndicatorEquation
        Function used to compute it
    targets : list
        Targets associated with this indicator,
        default is an empty list

    Notes
    -----

    There is a helping decorator that can be used to register any
    new Indicator, so there is no need to construct them directly
    """

    name: str
    units: str
    required_variables: set
    sdg_parameters: SdgParameters
    equation: IndicatorEquation = field(repr=False)
    targets: list = field(default_factory=list)

    def compute(self, data: Dataset) -> DataArray:
        """Compute this it by calling its equation
        with the provided data

        Parameters
        ----------
        data : Dataset
            Data to compute this indicator

        Returns
        -------
        DataArray
            Computed data for this indicator
        """
        # TODO: test if the required variables are available
        result = self.equation(data)
        result.attrs["long_name"] = self.name
        result.attrs["units"] = self.units
        return result

    def plot(self, data):
        """Plot this indicator (compute it if necessary)"""
        fig, ax = subplots()

        indicator = data.get(self.name, self.compute(data))

        indicator.sel(Region="World", Model="IMAGE 3.2").plot(
            x="Time", hue="Scenario", ax=ax
        )
        if self.targets:
            for t in self.targets:
                ax.scatter(t[0], t[1])
        ax.text(
            x=0.01,
            y=0.02,
            s=str(self.sdg_parameters),
            horizontalalignment="left",
            verticalalignment="center",
            transform=fig.transFigure,
        )
        return fig, ax


default_indicators = {}
"""The default indicators provided by this package are stored here"""


def register(*, name: str, cls: Indicator = Indicator, **kwargs) -> IndicatorEquation:
    """A decorator that can be used in a function to register
    any new Indicator computed with it

    Parameters
    ----------
    name : str
        Name of the indicator
    cls : Indicator, optional
        Its class, by default Indicator
    kwargs :
        Any additional argument used to construct cls, like units,
        required_variables, targets and more

    Notes
    -----
    There is no need to provide the equation as a keyword argument,
    since it is obtained as the decorated function

    Examples
    --------

    Decorators are a sintax sugar in Python. In this case, they simplify
    the process of registering new indicators in the dictionary
    `default_indicators`. Use `register` as a function decorator
    provinding any additional information about the indicator.

    See the example:

    >>> @register(
    ...     name="Food Price",
    ...     units="index (2010 = 1)",
    ...     required_variables={"Price|Agriculture|Non-Energy Crops|Index"},
    ...     sdg_parameters=SdgParameters(is_indicator=True, number="2.c.1"),
    ... )
    ... def _compute_food_price(data):
    ...     return data["Price|Agriculture|Non-Energy Crops|Index"].copy()

    Notice the code above is the equivalent of doing:

    >>> def compute_food_price(data):
    ...     return data["Price|Agriculture|Non-Energy Crops|Index"].copy()
    >>> default_indicators["Food Price"] = Indicator(
    ...     name="Food Price",
    ...     units="index (2010 = 1)",
    ...     required_variables={"Price|Agriculture|Non-Energy Crops|Index"},
    ...     sdg_parameters=SdgParameters(is_indicator=True, number="2.c.1"),
    ...     function = compute_food_price
    ... )
    """

    def decorator(function: IndicatorEquation) -> IndicatorEquation:
        # TODO: this is a good place to get the required
        #       variables automatically with inspect.getsource and regrex,
        #       in order to avoid repetition when registering indicators
        default_indicators[name] = cls(name=name, equation=function, **kwargs)
        return function

    return decorator


@register(
    name="Food Price",
    units="index (2010 = 1)",
    required_variables={"Price|Agriculture|Non-Energy Crops|Index"},
    sdg_parameters=SdgParameters(is_indicator=True, number="2.c.1"),
)
def _compute_food_price(data):
    return data["Price|Agriculture|Non-Energy Crops|Index"].copy()


@register(
    name="Forest Area",
    units="million ha",
    required_variables={"Land Cover|Forest"},
    sdg_parameters=SdgParameters(is_indicator=False, number="15.1.1"),
)
def _compute_forest_area(data):
    return data["Land Cover|Forest"].copy()


@register(
    name="Forest Area Share",
    units="",
    required_variables={
        "Land Cover|Forest",
        "Land Cover",
    },
    sdg_parameters=SdgParameters(is_indicator=True, number="15.1.1"),
)
def _compute_forest_area_share(data):
    return data["Land Cover|Forest"] / data["Land Cover"]


def _get_requirements_from_function(function: IndicatorEquation) -> set:
    def clean_comments(text):
        text = re.sub(r"['\"]{3}.*['\"]{3}", "", text, flags=re.DOTALL)
        text = re.sub(r"#.*", "", text)
        return text

    def get_source(function):
        return inspect.getsource(function)

    pattern = r"data\[['\"]([\w\s|]+)['\"]\]"
    result = re.findall(pattern, clean_comments(get_source(function)))

    if not result:
        raise ValueError("Impossible to obtain requirements from function")

    return set(result)


def get_requirements_intersection(
    name: str, indicators: MutableMapping = None
) -> dict[str, tuple]:
    """Obtain the intersection in the requirements set
    between an indicator named `name` and the remaining
    ones in `indicators`.

    Parameters
    ----------
    name : str
        Name of the indicator used for comparison
    indicators : MutableMapping, optional
        A container with indicators to be compared with.
        f None, `default_indicator` are used, by default None

    Returns
    -------
    dict[str, tuple]
        A dictionary, bing the keys the names of any others
        indicators where an intersection in the requirements set
        were found, and the values are the requirements in the intersection
    """
    if indicators is None:
        indicators = default_indicators
    result = {}
    required_variables = indicators[name].required_variables
    for key, indicator in indicators.items():
        if key == name:
            continue
        intersection = required_variables.intersection(indicator.required_variables)
        if intersection:
            result[key] = intersection
    return result


def plot_all(sdg_data: SdgData):
    """Plot all indicators in a given container

    Parameters
    ----------
    sdg_data : SdgData
        Container of indicators
    """
    for indicator in sdg_data.indicators.values():
        indicator.plot(sdg_data.data)
