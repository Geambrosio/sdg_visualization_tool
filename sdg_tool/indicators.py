import inspect
import itertools
import re
from loguru import logger
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, MutableMapping, Set

from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Rectangle
from matplotlib.pyplot import subplots, close
from xarray import DataArray, Dataset

from sdg_tool.targets import SdgAbsoluteTarget, SdgRelativeTarget, SdgTargetABC

from .data import SdgData

TARGET_COLORS = itertools.cycle("gainsboro darkgrey".split())


@dataclass
class SdgParameters:
    """A dataclass that describes the SDG parameters
    F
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
    target_list: List[SdgTargetABC] = field(default_factory=list)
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
        """
        What does a target need?
        Target can be relative or absolute
        Target value could be able to be calculated by itself (inside a the instance of the class maybe?)
            Relative targets need to be calculated because they depend on the indicator value in previous time-steps
                brainstorming: Absolute targets like zero hunger can be considered as relative: 100% reduction in people at risk of hunger compared to any previous year
        ok Target must have a target year (as first try: 2030, 2050, 2100)
        ok Target must show their source (Target Space, UN SDG, Remind-MAgPIE, ourselves)
        First to define the numerical target, and later to plot it on the figures 
        What happens if one indicator is used for more than one SDG, and the related targets aer different for each SDG?
            target calculation must be at the level of both SDG and Indicator
        """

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
    unit : str
        Its unit of measurement
    definition : str, optional
        Its description, by default None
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
    unit: str
    required_variables: set
    sdg_parameters: List[SdgParameters]
    equation: IndicatorEquation = field(repr=False)
    targets: list = field(default_factory=list)
    definition: str | None = None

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
        result.attrs["unit"] = self.unit
        return result

    def requirements_are_met(self, data: Dataset) -> bool:
        """Check if the required variables are available
        in the provided data

        Parameters
        ----------
        data : Dataset
            Data to check for the required variables

        Returns
        -------
        bool
            True if all required variables are available
        """
        return bool(self.missing_variables(data))

    def missing_variables(self, data: Dataset) -> Set[str]:

        return {r for r in self.required_variables if r not in data}

    def plot(self, data):
        """Plot this indicator (compute it if necessary)"""
        for sdg_param in self.sdg_parameters:
            fig, ax = subplots()

            self.plot_on_ax(data, sdg_param, fig, ax)

            fig.show()

    def plot_on_ax(self, data, sdg_param, fig, ax):

        indicator = data.get(self.name, self.compute(data)).sel(
            Region="World", Model="IMAGE 3.2", drop=True
        )

        indicator.plot(x="Time", hue="Scenario", ax=ax)

        ax.text(
            x=0.01,
            y=0.04,
            s=str(sdg_param),
            horizontalalignment="left",
            verticalalignment="center",
            transform=fig.transFigure,
        )

        for target, color in zip(sdg_param.target_list, TARGET_COLORS):
            x_year, y_target = target.calc_target(
                indicator.isel(
                    Scenario=0,
                    drop=True,
                )
            )

            x_lim = ax.get_xlim()
            y_lim = ax.get_ylim()

            rec_length = x_lim[-1] - x_year

            if target.is_max_value:
                rec_height = -(y_target - y_lim[0])
            else:
                rec_height = y_lim[-1] - y_target

            ax.add_patch(
                Rectangle(
                    (x_year, y_target),
                    rec_length,
                    rec_height,
                    color=color,
                ),
            )

            ax.text(
                x=0.99,
                y=0.04,
                s=str(target),
                horizontalalignment="right",
                verticalalignment="center",
                transform=fig.transFigure,
            )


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

    required_variables = get_var_names.findall(
        clean_comments(get_source(function)))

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
        Any additional argument used to construct cls, like unit,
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
    ...     unit="index (2010 = 1)",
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
    ...     unit="index (2010 = 1)",
    ...     required_variables={"Price|Agriculture|Non-Energy Crops|Index"},
    ...     sdg_parameters=SdgParameters(is_indicator=True, number="2.c.1"),
    ...     function = compute_food_price
    ... )
    """

    def decorator(function: IndicatorEquation) -> IndicatorEquation:
        # required_variables is computed automatically
        # when not provided as an argument
        if "required_variables" not in kwargs:
            kwargs["required_variables"] = _get_requirements_from_function(
                function)
        default_indicators[name] = cls(name=name, equation=function, **kwargs)
        return function

    return decorator


@register(
    name="Food Price Index",
    definition="Food Price index for non-energy crops and livestock",
    unit="index (2020 = 1)",
    required_variables={
        "Price|Agriculture|Non-Energy Crops and Livestock|Index"},
    sdg_parameters=SdgParameters(
        is_indicator=True, number="2.c.1", is_main=False),
)
def _compute_food_price(data):
    return data["Price|Agriculture|Non-Energy Crops and Livestock|Index"].copy()


@register(
    name="Livestock Price Index",
    definition="weighted average price index of livestock",
    unit="index (2020 = 1)",
    required_variables={"Price|Agriculture|Livestock|Index"},
    sdg_parameters=SdgParameters(
        is_indicator=True, number="2.c.1", is_main=False),
)
def _compute_food_price(data):
    return data["Price|Agriculture|Livestock|Index"].copy()


@register(
    name="Non-Energy Crop Price Index",
    definition="weighted average price index of Non-Energy Crops",
    unit="index (2020 = 1)",
    required_variables={"Price|Agriculture|Non-Energy Crops|Index"},
    sdg_parameters=SdgParameters(
        is_indicator=True, number="2.c.1", is_main=False),
)
def _compute_food_price(data):
    return data["Price|Agriculture|Non-Energy Crops|Index"].copy()


# @register(
#     name="Land Cover|Forest",
#     definition="Forest area",
#     unit="million ha",
#     required_variables={"Land Cover|Forest"},
#     sdg_parameters=SdgParameters(
#         is_indicator=False, number="15", is_main=False
#     ),  # test suggestion: if is_indicator = True, number must be: x.x.x
#     #  add functionality to select main indicators per project, not just defined by PICASSO team
# )
# def _compute_forestland(data):
#     return data["Land Cover|Forest"].copy()'


@register(
    name="Forestland (share)",
    definition="Share of forestland in total land area",
    unit="%",
    required_variables={
        "Land Cover|Forest",
        "Land Cover",
    },
    sdg_parameters=SdgParameters(
        is_indicator=True,
        number="15.1.1",
        is_main=True,
        target_list=[
            SdgRelativeTarget(
                "van Vuuren et al. 2022",
                2015,
                2030,
                1.0,
                False,
            ),
        ],
    ),
)
def _compute_share_of_forestland(data):
    return data["Land Cover|Forest"].copy() / data["Land Cover"].copy()


@register(
    name="Non-Energy Agricultural Production",
    definition="Food and feed agricultural production",
    unit="million t DM/yr",
    required_variables={
        "Agricultural Production|Non-Energy",
    },
    sdg_parameters=SdgParameters(
        is_indicator=False, number="2", is_main=False),
)
def _compute_non_energy_agricultural_production(data):
    return data["Agricultural Production|Non-Energy"].copy()


@register(  # It is a Planetary boundary
    name="Cropland",
    definition="Agricultural cropland for food and feed",
    unit="million ha",
    required_variables={
        "Land Cover|Cropland",
    },
    sdg_parameters=SdgParameters(
        is_indicator=False, number="2", is_main=False, target_list=[
            # Add reference Willett EAT-Lancet
            # https://www.thelancet.com/journals/lancet/article/PIIS0140-6736(18)31788-4/fulltext
            # target year should be 1st year of estimation because its a planetary boundary
            SdgAbsoluteTarget("Willett et al. 2019", 2005, 13.0),
        ],),
)
def _compute_agricultural_area(data):
    return data["Land Cover|Cropland"].copy()


@register(
    name="Agricultural Area (share)",
    definition="Agricultural area used for crop and pasture relative to total land area",
    unit="%",
    required_variables={
        "Land Cover|Pasture",
        "Land Cover|Cropland",
        "Land Cover",
    },
    sdg_parameters=SdgParameters(
        is_indicator=False, number="2", is_main=False),
)
def _compute_agricultural_area(data):
    return (
        data["Land Cover|Pasture"].copy() + data["Land Cover|Cropland"].copy()
    ) / data["Land Cover"].copy()


# @register(  # Maybe this indicator seems a bit over the reasonable due to the averaging. Keep it or not?
#     name="Agricultural Yield",
#     definition="Mean agricultural yields for cereal, oilcrops and sugarcrops",
#     unit="t DM/ha/yr",
#     required_variables={
#         "Yield|Sugarcrops",
#         "Yield|Oilcrops",
#         "Yield|Cereal",
#     },
#     sdg_parameters=SdgParameters(
#         is_indicator=False, number="2", is_main=False),
# )
# def _compute_agricultural_yields(data):
#     return (
#         data["Yield|Sugarcrops"].copy()
#         + data["Yield|Oilcrops"].copy()
#         + data["Yield|Cereal"].copy()
#     ) / 3


@register(
    name="Nitrogen use on Cropland",
    definition="Total nitrogen inputs on agriculture",
    unit="Tg N/yr",
    required_variables={
        "Fertilizer Use|Nitrogen",
    },
    sdg_parameters=[
        # SdgParameters(
        #     is_indicator=False,
        #     number="2",
        #     is_main=False,
        #     target_list=[
        #         SdgAbsoluteTarget("Willett et al. 2019", 2030, 90.0),
        #         SdgAbsoluteTarget("Soergel et al. 2021", 2050, 90.0),
        #     ],
        # ),
        SdgParameters(
            is_indicator=False,
            number="15",
            is_main=False,
            target_list=[
                # Add reference Willett EAT-Lancet
                # https://www.thelancet.com/journals/lancet/article/PIIS0140-6736(18)31788-4/fulltext
                # target year should be 1st year of estimation because its a planetary boundary
                SdgAbsoluteTarget("Willett et al. 2019", 2005, 90.0),
                # SdgAbsoluteTarget("Soergel et al. 2021", 2050, 90.0), no need for another target as it uses the same as 2030
            ],
        ),
    ],
)
def _compute_nitrogen_use(data):
    return data["Fertilizer Use|Nitrogen"].copy()


@register(
    name="Global Mean Temperature Increase",
    definition="Global Mean Temperature Increase (GMTI) since pre-industrial era",
    unit="°C",
    required_variables={
        "Temperature|Global Mean",
    },
    sdg_parameters=[
        # SdgParameters(
        #     is_indicator=False,
        #     number="3",
        #     is_main=False,
        #     target_list=[
        #         SdgAbsoluteTarget("Paris Agreement", 2100, 2.0),
        #         SdgAbsoluteTarget("Paris Agreement", 2100, 1.5),
        #     ],
        # ),
        # SdgParameters(
        #     is_indicator=False,
        #     number="11",
        #     is_main=False,
        #     target_list=[
        #         SdgAbsoluteTarget("Paris Agreement", 2100, 2.0),
        #         SdgAbsoluteTarget("Paris Agreement", 2100, 1.5),
        #     ],
        # ),
        SdgParameters(
            is_indicator=False,
            number="13",
            is_main=True,
            target_list=[
                # SdgAbsoluteTarget("Paris Agreement", 2100, 2.0),  #Remove 2 degree as target
                # For planetary boundaries, the initial target year should always be the earliest possible
                SdgAbsoluteTarget("UNFCCC, 2015", 2005, 1.5),
            ],
        ),
    ],
)
def _compute_global_mean_temperature_increase(data):
    return data["Temperature|Global Mean"].copy()


@register(
    name="Water Consumption",
    definition=" Water Withdrawal for electricity, industrial, irrigation and municipal use",
    unit="km3/yr",
    required_variables={
        "Water Withdrawal",
    },
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="6",
        is_main=False,
        target_list=[
            # For planetary boundaries, the initial target year should always be the earliest possible
            # https://www.thelancet.com/journals/lancet/article/PIIS0140-6736(18)31788-4/fulltext
            SdgAbsoluteTarget("Willett et al. 2019", 2005, 2500.0),
        ],
    ),
)
def _compute_water_withdrawal(data):
    return data["Water Withdrawal"].copy()


@register(
    name="Electricity Access (share)",
    definition="Share of population with electricity access",
    unit="%",
    required_variables={"Population|Electricity Access", "Population"},
    sdg_parameters=SdgParameters(
        is_indicator=True,
        number="7.1.1",
        is_main=True,
        target_list=[
            SdgAbsoluteTarget(
                "van Vuuren et al. 2022",
                2030,
                1,
                False,
            ),
            # SdgAbsoluteTarget(
            #     "van Vuuren et al. 2022",
            #     2050,
            #     1,
            #     False,
            # ),
        ],
    ),
)
def _compute_proportion_of_population_with_access_to_electricity(data):
    return data["Population|Electricity Access"].copy() / data["Population"].copy()


@register(
    name="Primary Energy intensity (per US$)",
    definition="Primary energy per unit of GDP PPP",
    unit="EJ/billion US$2010",
    required_variables={"Primary Energy", "GDP|PPP"},
    sdg_parameters=SdgParameters(
        is_indicator=True,
        number="7.3.1",
        is_main=False,
    ),
)
def _compute_primary_energy_intensity(data):
    return data["Primary Energy"].copy() / data["GDP|PPP"].copy()


@register(
    name="Carbon price",
    definition="CO2 emission price",
    unit="US$2010/t CO2",
    required_variables={"Price|Carbon"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="7",
        is_main=False,
    ),
)
def _compute_co2_price(data):
    return data["Price|Carbon"].copy()


@register(
    name="Bioenergy cropland (share)",
    definition="Bioenergy cropland in relation to total land area",
    unit="%",
    required_variables={"Land Cover|Cropland|Energy Crops", "Land Cover"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="7",
        is_main=False,
    ),
)  # new test: if there is "share"in the indicator name, unit must be "%".
def _compute_bioenergy_land_use_share(data):
    return data["Land Cover|Cropland|Energy Crops"].copy() / data["Land Cover"].copy()


@register(  # the growth part is missing, there is only the per capita
    name="Growth rate of GDP per capita",
    definition="GDP/cap (PPP) growth rate",
    unit="%",
    required_variables={"GDP|PPP", "Population"},
    sdg_parameters=SdgParameters(
        is_indicator=True,
        number="8.1.1",
        is_main=True,
    ),
)
def _compute_gdp_growth_per_capita(data):
    return (
        data["GDP|PPP"].copy() / data["Population"].copy()
    )  # the growth part is missing, there is only the per capita


@register(
    name="GDP intensity (per Mt CO2-equiv emission)",
    unit="billion US$2010/Mt CO2-equiv",
    required_variables={"GDP|PPP", "Emissions|Kyoto Gases"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="9",
        is_main=False,
    ),
)
def _compute_gdp_emission_intensity(data):
    return data["GDP|PPP"].copy() / data["Emissions|Kyoto Gases"].copy()


@register(
    name="Share of coal in energy mix",
    unit="",
    required_variables={"Primary Energy|Coal", "Primary Energy"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="9",
        is_main=False,
    ),
)
def _share_of_coal_in_energy_mix(data):
    return data["Primary Energy|Coal"].copy() / data["Primary Energy"].copy()


@register(
    # rate is not possible. there is no total material comsumption
    name="Material recycling rate (plastics and chemicals)",
    unit="Mt/year",
    required_variables={"Material recycling|Chemicals",
                        "Material recycling|Plastics"},
    sdg_parameters=[
        SdgParameters(
            is_indicator=False,
            number="11",
            is_main=False,
        ),
        SdgParameters(
            is_indicator=True,
            number="12.5.1",
            is_main=True,
        ),
    ],  # Test suggestion for added indicators: if is_indicator = false, then is_main = False.
    # update: does not work!!! There are cases where it is not an original indicator but it is a main indicator.
)
def _compute_material_recycling_rate(data):
    return (
        data["Material recycling|Chemicals"].copy()
        + data["Material recycling|Plastics"].copy()
    )


@register(
    name="Urban Population (share)",
    definition="share of population living in urban areas",
    unit="%",
    required_variables={
        "Population|Urban",
        "Population",
    },  # diferentiate features only for image and available for other models. One example is about endogenous/non-endogenous variables.
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="11",
        is_main=False,
    ),
)
def _compute_share_of_urban_population(data):
    return data["Population|Urban"].copy() / data["Population"].copy()


@register(
    name="Non-energy Agricultural Production",
    definition="Total food and feed production",
    unit="million t DM/yr",
    required_variables={"Agricultural Production|Non-Energy"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="12",
        is_main=False,
    ),
)
def _compute_total_food_production(data):
    return data["Agricultural Production|Non-Energy"].copy()


@register(
    name="GDP (PPP)",
    definition="Gross Domestic Product based on purchasing power parity",
    unit="billion US$2010/yr",
    required_variables={"GDP|PPP"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="12",
        is_main=False,
    ),
)
def _compute_gdp_(data):
    return data["GDP|PPP"].copy()


@register(
    name="Drinking Water Access (share)",
    definition="Proportion of population using safely managed drinking water services",
    unit="%",
    required_variables={"Population|Drinking Water Access", "Population"},
    sdg_parameters=[
        SdgParameters(
            is_indicator=True,
            number="6.1.1",
            is_main=False,
            target_list=[
                SdgAbsoluteTarget("van Vuuren et al. 2022", 2030, 1.0),
            ],
        ),
        SdgParameters(
            is_indicator=False,
            number="3",
            is_main=False,
        ),
    ],
)
def _compute_drinking_water_(data):
    return data["Population|Drinking Water Access"].copy() / data["Population"].copy()


@register(
    name="Energy demand for public transport per capita",
    unit="EJ/yr/pc",
    required_variables={"Final Energy|Transportation|Passenger", "Population"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="11",
        is_main=False,
    ),
)
def _compute_energy_demand_public_transport_pc_(data):
    return (
        data["Final Energy|Transportation|Passenger"].copy() /
        data["Population"].copy()
    )


@register(
    name="Net GHG emissions",
    definition="GHG positive and negative emissions",
    unit="Mt CO2-equiv/yr",
    required_variables={
        "Emissions|Kyoto Gases"
    },  # make sure that this already represent net emissions!!!
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="13",
        is_main=True,
    ),
)
def _compute_net_ghg_emissions_(data):
    return data["Emissions|Kyoto Gases"].copy()


@register(
    name="Net GHG emissions per capita",
    definition="GHG positive and negative emissions per capita",
    unit="Mt CO2-equiv/yr/pc",
    required_variables={
        "Emissions|Kyoto Gases",
        "Population",
    },  # make sure that this already represent net emissions!!!
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="13",
        is_main=False,
    ),
)
def _compute_net_ghg_emissions_pc_(data):
    return data["Emissions|Kyoto Gases"].copy() / data["Population"].copy()


@register(
    name="Energy Demand",
    definition="Total final energy demand",
    unit="EJ/yr",
    required_variables={"Final Energy"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="13",
        is_main=False,
    ),
)
def _compute_energy_demand_(data):
    return data["Final Energy"].copy()


@register(
    name="Energy Demand per capita",
    definition="Total final energy demand per capita",
    unit="EJ/yr/pc",
    required_variables={"Final Energy", "Population"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="13",
        is_main=False,
    ),
)
def _compute_energy_demand_(data):
    return data["Final Energy"].copy() / data["Population"].copy()


@register(
    name="Sanitation Access (share)",
    definition="Share of population with sanitation access",
    unit="%",
    required_variables={"Population|Sanitation Acces", "Population"},
    sdg_parameters=SdgParameters(
        is_indicator=True,
        number="6.2.1",
        is_main=True,
        target_list=[
            SdgAbsoluteTarget("van Vuuren et al. 2022", 2030, 1.0),
        ],
    ),
)
def _share_of_pop_sanitation_access(data):
    return data["Population|Sanitation Acces"].copy() / data["Population"].copy()


@register(
    name="Electricity Access (share)",
    definition="Share of population with electricity access",
    unit="%",
    required_variables={"Population|Electricity Access", "Population"},
    sdg_parameters=SdgParameters(
        is_indicator=True,
        number="7.1",
        is_main=True,
        target_list=[
            SdgAbsoluteTarget("van Vuuren et al. 2022", 2030, 1.0),
        ],
    ),
)
def _share_of_pop_electricity_access(data):
    return data["Population|Electricity Access"].copy() / data["Population"].copy()


@register(
    name="Solid Fuels (share)",
    definition="Share of population relying on solid fuels",  # for cooking?
    unit="%",
    required_variables={"Population|Relying on Solid Fuels", "Population"},
    sdg_parameters=SdgParameters(
        is_indicator=True,
        number="7.1",
        is_main=True,
        target_list=[
            SdgAbsoluteTarget("van Vuuren et al. 2022", 2030, 0.0),
        ],
    ),
)
def _share_of_pop_solid_fuels(data):
    return data["Population|Electricity Access"].copy() / data["Population"].copy()


@register(
    name="Food waste (share)",
    definition="Food waste per capita by food demand per capita",
    unit="%",
    required_variables={"Food Demand", "Food Waste|Per capita"},
    sdg_parameters=SdgParameters(
        is_indicator=True,
        number="12.3.1",
        is_main=True,
        target_list=[
            SdgAbsoluteTarget("van Vuuren et al. 2022", 2030, 0.15),
        ],
    ),
)
def _share_of_food_waste(data):
    return data["Food Waste|Per capita"].copy() / data["Food Demand"].copy()


@register(
    name="Food Waste (per capita)",
    definition="Amount of food (agriculture and livestock) per capita that is disposed and not consumed",
    unit="kcal/cap/day",
    required_variables={"Food Waste|Per capita"},
    sdg_parameters=SdgParameters(
        is_indicator=True,
        number="12.3.1",
        is_main=True,
    ),
)
def _share_of_food_waste(data):
    return data["Food Waste|Per capita"].copy()


@register(
    name="Radiative forcing",
    definition="Change in Earth's energy balance",
    unit="W/m2",
    required_variables={"Forcing"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="13",
        is_main=False,
         target_list=[
             # What is the original source of this target?
             SdgAbsoluteTarget("UNFCCC, 2015", 2100, 1.9),
             # What is the original source of this target?
             # SdgAbsoluteTarget("find source", 2100, 2.6),
         ],
    ),
)
def _radiative_forcing(data):
    return data["Forcing"].copy()


@register(
    name="Water scarcity (area)",
    definition="area under water scarcity",
    unit="million ha",
    required_variables={"Water Scarcity|Area"},
    sdg_parameters=SdgParameters(
        is_indicator=True,
        number="6.4.2",
        is_main=True,
        target_list=[
            SdgRelativeTarget("van Vuuren et al. 2022", 2015, 2030, 1.0),
        ],
    ),
)
def _area_water_scarcity(data):
    return data["Water Scarcity|Area"].copy()


@register(
    name="Water scarcity (population)",
    definition="Population living under water scarcity",
    unit="million",
    required_variables={"Water Scarcity|Population"},
    sdg_parameters=SdgParameters(
        is_indicator=True,
        number="6.4.2",
        is_main=True,
    ),
)
def _area_water_scarcity(data):
    return data["Water Scarcity|Population"].copy()


@register(
    name="Drinking Water Access (share)",
    definition="Share of population with access to drinking water",
    unit="%",
    required_variables={"Population|Drinking Water Access", "Population"},
    sdg_parameters=SdgParameters(
        is_indicator=True,
        number="6.1.1",
        is_main=True,
        target_list=[
            SdgAbsoluteTarget("van Vuuren et al. 2022", 2030, 1.0),
        ],
    ),
)
def _share_population_drinking_water(data):
    return data["Population|Drinking Water Access"].copy() / data["Population"].copy()


@register(
    name="Risk of Hunger",
    definition="Number of people at risk of hunger",
    unit="million",
    required_variables={"Population|Risk of Hunger"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="2.1",
        is_main=False,
        target_list=[
            SdgAbsoluteTarget("van Vuuren et al. 2022", 2030, 0.0),
        ],
    ),
)
def _population_risk_hunger(data):
    return data["Population|Risk of Hunger"].copy()

# remember to create a template for the SDG tool to be used in the RT. I only need variable name and unit for it


@register(
    name="Gini Inequality Index ",
    definition="Gini coefficient",
    unit="%",  # double check
    required_variables={
        "Inequality index|Gini"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="10",
        is_main=True,
    ),
)
def _gini(data):
    return data["vInequality index|Gini"].copy()


@register(
    name="Industrial CO2 Emissions intensity (per US$)",
    definition="Industry and Industrial Processes CO2 emission per unit of value added",
    unit="Mt CO2/yr/US$",  # double check
    required_variables={
        "Emissions|CO2|Industry and Industrial Processes", "GDP|PPP"},
    sdg_parameters=SdgParameters(
        is_indicator=True,
        number="9.4.1",
        is_main=True,
    ),
)
def _co2_industry_emiss_intensity(data):
    return data["Emissions|CO2|Industry and Industrial Processes"].copy()/data["GDP|PPP"].copy()


@register(
    name="BII Plants",
    definition="Terrestrial Biodiversity Intactness Index for plants (based on land use)",
    unit="%",
    required_variables={
        "Terrestrial Biodiversity|BII"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="15",
        is_main=False,
        target_list=[
            SdgRelativeTarget("van Vuuren et al. 2022", 2020, 2030, 1.0),
        ],
    ),
)
def _co2_industry_emiss_intensity(data):
    return data["Terrestrial Biodiversity|BII"].copy()


@register(
    name="MSA Plants",
    definition="Terrestrial Biodiversity for plants - Mean Species Abundance (based on land use, nitrogen deposition and climate change)",
    unit="%",
    required_variables={
        "Terrestrial Biodiversity|MSA"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="15",
        is_main=False,
        target_list=[
            SdgRelativeTarget("van Vuuren et al. 2022", 2020, 2030, 1.0),
        ],
    ),
)
def _co2_industry_emiss_intensity(data):
    return data["Terrestrial Biodiversity|MSA"].copy()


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
        intersection = required_variables.intersection(
            indicator.required_variables)
        if intersection:
            result[key] = intersection
    return result


def count_necessary_figures(indicators: dict) -> int:
    count = 0
    for indicator in indicators.values():
        for sdg_param in indicator.sdg_parameters:
            count += 1
    return count


def plot_all(sdg_data: SdgData, fig_file_name: str = None):
    """Plot all indicators in a given container

    Parameters
    ----------
    sdg_data : SdgData
        Container of indicators
    """

    if fig_file_name is not None:
        pp = PdfPages(fig_file_name)

    for indicator in sdg_data.indicators.values():

        missing_variables = {
            r for r in indicator.required_variables if r not in sdg_data.data
        }

        if missing_variables:
            logger.warning(
                f"It was not possible to compute indicator='{indicator.name}' because of {missing_variables=}"
            )
            continue

        for sdg_param in indicator.sdg_parameters:
            fig, ax = subplots()

            indicator.plot_on_ax(
                sdg_data.data,
                sdg_param,
                fig,
                ax,
            )

            ax.set_title("Model = IMAGE 3.2")

            fig.tight_layout()

            fig.savefig(pp, format="pdf")

        if fig_file_name is None:
            fig.show()
        else:
            fig.savefig(pp, format="pdf")

    if fig_file_name is not None:
        pp.close()
