from dataclasses import dataclass, field
from typing import Callable, MutableMapping, Dict, Set, List, Any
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
    sdg_parameters: List[SdgParameters]
    equation: IndicatorEquation = field(repr=False)
    targets: list = field(default_factory=list)

    def __post_init__(self):
        if not isinstance(self.sdg_parameters, list):
            self.sdg_parameters = [self.sdg_parameters]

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
        for sdg_param in self.sdg_parameters:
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
                s=str(sdg_param),
                horizontalalignment="left",
                verticalalignment="center",
                transform=fig.transFigure,
            )
            fig.show()


default_indicators = {}
"""The default indicators provided by this package are stored here"""


def _get_requirements_from_function(function: IndicatorEquation) -> Set[str]:
    """This is a helper function that gets the set of variables required
    to compute a given function. This method uses regular expressions to
    get the variables' names from the function's source code.
    It looks for the signature `data["<var_name>"]` to get each variable.
    Notice that it may not support functions with certain complexity, but it
    is always possible to set the requirements manually for those cases.

    Parameters
    ----------
    function : IndicatorEquation
        Indicator's equations

    Returns
    -------
    set
        Set with the required variables

    Raises
    ------
    ValueError
        If no variable is found

    Examples
    --------

    >>> def _compute_food_price(data):
    ...     return data["Price|Agriculture|Non-Energy Crops|Index"].copy()
    >>> _get_requirements_from_function(_compute_food_price)
    ... {"Price|Agriculture|Non-Energy Crops|Index"}
    """

    def clean_comments(text):
        block_comments = re.compile(
            r"""
            (?P<quotes>'{3}|\"{3}) # They beguin with triple quotes
            .*                     # contain anything
            (?P=quotes)            # and end with triple quotes
            """,
            flags=re.VERBOSE | re.DOTALL,
        )
        inline_comments = re.compile(r"#.*")  # anything after "#"
        text = block_comments.sub("", text)
        text = inline_comments.sub("", text)
        return text

    def get_source(function):
        return inspect.getsource(function)

    get_var_names = re.compile(
        r"""
        data                      # Name of the dictionary (hardcoded for now)
        \[                        # Opening brackets
            (?P<quote>'|\")       # Quote mark (single or double)
            (?P<var_name>[^'\"]+) # Var name, anything without quote mark
            (?P=quote)            # Quote mark
        \]                        # Closing brackets
        """,
        flags=re.VERBOSE,
    )

    required_variables = get_var_names.findall(clean_comments(get_source(function)))

    if not required_variables:
        raise ValueError(
            "Impossible to obtain requirements from function"
        )  # be more specific: "required variable(s) for this function are not available in the input dataset"

    return set(map(lambda x: x[1], required_variables))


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
        # required_variables is computed automatically
        # when not provided as an argument
        if "required_variables" not in kwargs:
            kwargs["required_variables"] = _get_requirements_from_function(function)
        default_indicators[name] = cls(name=name, equation=function, **kwargs)
        return function

    return decorator


@register(
    name="Food Price",
    units="index (2010 = 1)",
    required_variables={"Price|Agriculture|Non-Energy Crops and Livestock|Index"},
    sdg_parameters=SdgParameters(is_indicator=True, number="2.c.1", is_main=False),
)
def _compute_food_price(data):
    return data[
        "Price|Agriculture|Non-Energy Crops and Livestock|Index"
    ].copy()  #  Why .copy() here?


@register(
    name="Forestland",
    units="million ha",
    required_variables={"Land Cover|Forest"},
    sdg_parameters=SdgParameters(
        is_indicator=False, number="15", is_main=False
    ),  #  test suggestion: if is_indicator = True, number must be: x.x.x
    #  add functionallity to select main indicators per project, not just defined by PICASSO team
)
def _compute_forestland(data):
    return data["Land Cover|Forest"].copy()


@register(
    name="Share of forestland",
    units="",
    required_variables={"Land Cover|Forest", "Land Cover",},
    sdg_parameters=[
        SdgParameters(is_indicator=True, number="15.1.1", is_main=True),
        SdgParameters(is_indicator=True, number="15.2.1", is_main=True),
    ],
    targets="No further decrease in forestland from current value. Target Space",
)
def _compute_share_of_forestland(data):
    return data["Land Cover|Forest"].copy() / data["Land Cover"].copy()


@register(
    name="Non-Energy Agricultural Production",
    units="million t DM/yr",
    required_variables={"Agricultural Production|Non-Energy",},
    sdg_parameters=SdgParameters(is_indicator=False, number="2", is_main=False),
)
def _compute_non_energy_agricultural_production(data):
    return data["Agricultural Production|Non-Energy"].copy()


@register(
    name="Agricultural Area (crops + pasture)",
    units="million ha",
    required_variables={"Land Cover|Pasture", "Land Cover|Cropland",},
    sdg_parameters=SdgParameters(is_indicator=False, number="2", is_main=False),
)
def _compute_agriculture_area(data):
    return data["Land Cover|Pasture"].copy() + data["Land Cover|Cropland"].copy()


@register(
    name="Agricultural Yields (cereal + oilcrops + sugarcrops)",
    units="t DM/ha/yr",
    required_variables={"Yield|Sugarcrops", "Yield|Oilcrops", "Yield|Cereal",},
    sdg_parameters=SdgParameters(is_indicator=False, number="2", is_main=False),
)
def _compute_agricultural_yields(data):
    return (
        data["Yield|Sugarcrops"].copy()
        + data["Yield|Oilcrops"].copy()
        + data["Yield|Cereal"].copy()
    )


@register(
    name="Nitrogen Usage",
    units="Tg N/yr",
    required_variables={"Fertilizer Use|Nitrogen",},
    sdg_parameters=SdgParameters(is_indicator=False, number="2", is_main=False),
)
def _compute_agricultural_yields(data):
    return data["Fertilizer Use|Nitrogen"].copy()


@register(
    name="Global Mean Temperature Increase",
    units="°C",
    required_variables={"Temperature|Global Mean",},
    sdg_parameters=SdgParameters(
        is_indicator=True,
        number="3",
        is_main=True,  # number here relates to SDG3 (health)
    ),  # Global mean temperature is a main indicators for SDG13, but not for sdg3. How to treat these different cases?
    targets="GMTI in 2100 < 2°C, from paris agreement. GMTI in 2100 < 1.5°C, from paris agreement",
)
def _compute_global_mean_temperature_increase(data):
    return data["Temperature|Global Mean"].copy()


@register(
    name="Water Withdrawal (electricity + industrial + irrigation + municipal)",
    units="°C",
    required_variables={
        "Water Withdrawal|Electricity",
        "Water Withdrawal|Industrial Water",
        "Water Withdrawal|Irrigation",
        "Water Withdrawal|Municipal Water",
    },
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="6",
        is_main=False,  # 6.4.2  Level of water stress: freshwater withdrawal as a proportion of available freshwater resources. Can we have available freshwater from IMAGE?
        # The sum of the required variable is always higher than the variable "Water Withdrawal". Why? Shouldn't be equal?
    ),
)
def _compute_water_withdrawal(data):
    return (
        data["Water Withdrawal|Electricity"].copy()
        + data["Water Withdrawal|Industrial Water"].copy()
        + data["Water Withdrawal|Irrigation"].copy()
        + data["Water Withdrawal|Municipal Water"].copy()
    )


@register(
    name="Proportion of population with access to electricity",
    units="",
    required_variables={"Population|Electricity Access", "Population"},
    sdg_parameters=SdgParameters(is_indicator=True, number="7.1.1", is_main=True,),
)
def _compute_proportion_of_population_with_access_to_electricity(data):
    return data["Population|Electricity Access"].copy() / data["Population"].copy()


@register(
    name="Primary energy intensity",
    units="EJ/billion US$2010",
    required_variables={"Primary Energy", "GDP|PPP"},
    sdg_parameters=SdgParameters(is_indicator=True, number="7.3.1", is_main=False,),
)
def _compute_primary_energy_intensity(data):
    return data["Primary Energy"].copy() / data["GDP|PPP"].copy()


@register(
    name="CO2 price",
    units="US$2010/t CO2",
    required_variables={"Price|Carbon"},
    sdg_parameters=SdgParameters(is_indicator=False, number="7", is_main=False,),
)
def _compute_co2_price(data):
    return data["Price|Carbon"].copy()


@register(
    name="Bioenergy land-use share",
    units="%",
    required_variables={"Land Cover|Cropland|Energy Crops", "Land Cover"},
    sdg_parameters=SdgParameters(is_indicator=False, number="7", is_main=False,),
)
def _compute_bioenergy_land_use_share(data):
    return data["Land Cover|Cropland|Energy Crops"].copy() / data["Land Cover"].copy()


@register(
    name="GDP growth per capita",
    units="%",
    required_variables={"GDP|PPP", "Population"},
    sdg_parameters=SdgParameters(is_indicator=True, number="8.1.1", is_main=True,),
)
def _compute_gdp_growth_per_capita(data):
    return (
        data["GDP|PPP"].copy() / data["Population"].copy()
    )  # the growth part is missing, there is only the per capita


@register(
    name="GDP emission intensity",
    units="billion US$2010/Mt CO2-equiv",
    required_variables={"GDP|PPP", "Emissions|Kyoto Gases"},
    sdg_parameters=SdgParameters(is_indicator=False, number="9", is_main=False,),
)
def _compute_gdp_emission_intensity(data):
    return data["GDP|PPP"].copy() / data["Emissions|Kyoto Gases"].copy()


@register(
    name="Share of coal in energy mix",
    units="%",
    required_variables={"Primary Energy|Coal", "Primary Energy"},
    sdg_parameters=SdgParameters(is_indicator=False, number="9", is_main=False,),
)
def _share_of_coal_in_energy_mix(data):
    return data["Primary Energy|Coal"].copy() / data["Primary Energy"].copy()


### this one is already present in SDG3 ####
@register(
    name="Global Mean Temperature Increase",
    units="°C",
    required_variables={"Temperature|Global Mean",},
    sdg_parameters=SdgParameters(
        is_indicator=True,
        number="11",
        is_main=True,  # number here relates to SDG3 (health)
    ),  # Global mean temperature is a main indicators for SDG13, but not for sdg3. How to treat these different cases?
)
def _compute_global_mean_temperature_increase(data):
    return data["Temperature|Global Mean"].copy()


@register(
    name="Material recycling rate (plastics and chemichals)",  # rate is not possible. there is no total material comsumption
    units="Mt/year",
    required_variables={"Material recycling|Chemicals", "Material recycling|Plastics"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="11",
        is_main=False,  # Test suggestion for added indicators: if is_indicator = false, then is_main = False.
    ),
)
def _compute_material_recycling_rate(data):
    return (
        data["Material recycling|Chemicals"].copy()
        + data["Material recycling|Plastics"].copy()
    )


@register(
    name="Share of urban population",
    units="%",
    required_variables={
        "Population|Urban",
        "Population",
    },  ## diferentiate features only for image and available for other models. One example is about endogenous/non-endogenous variables.
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="11",
        is_main=False,  # Test suggestion for added indicators: if is_indicator = false, then is_main = False.
    ),
)
def _compute_share_of_urban_population(data):
    return data["Population|Urban"].copy() / data["Population"].copy()


## Already present for SDG11, but it is main indicators here in SDG12 ###
@register(
    name="Material recycling rate (plastics and chemichals)",  # rate is not possible. there is no total material comsumption
    units="Mt/year",
    required_variables={"Material recycling|Chemicals", "Material recycling|Plastics"},
    sdg_parameters=SdgParameters(
        is_indicator=True,
        number="12.5.1",
        is_main=True,  # Test suggestion for added indicators: if is_indicator = false, then is_main = False.
    ),
)
def _compute_material_recycling_rate(data):
    return (
        data["Material recycling|Chemicals"].copy()
        + data["Material recycling|Plastics"].copy()
    )


@register(
    name="Total food production",
    units="million t DM/yr",
    required_variables={"Agricultural Production|Non-Energy"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="12",
        is_main=False,  # Test suggestion for added indicators: if is_indicator = false, then is_main = False.
    ),
)
def _compute_total_food_production(data):
    return data["Agricultural Production|Non-Energy"].copy()


@register(
    name="GDP",
    units="billion US$2010/yr",
    required_variables={"GDP|PPP"},
    sdg_parameters=SdgParameters(is_indicator=False, number="12", is_main=False,),
)
def _compute_gdp_(data):
    return data["GDP|PPP"].copy()


# stopped here


def get_requirements_intersection(
    name: str, indicators: MutableMapping = None
) -> Dict[str, tuple]:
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
