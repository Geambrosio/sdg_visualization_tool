"""Module containing the indicators and targets for the SDG tool."""

from __future__ import annotations

import inspect
import itertools
import json
import re
from enum import Enum
from functools import wraps
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, MutableMapping

from loguru import logger
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Rectangle
from matplotlib.pyplot import subplots
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    computed_field,
    field_validator,
)

import sdg_tool.utils.xarray_accessor  # noqa: F401
from sdg_tool.targets import (
    SdgAbsolutePlanetaryTarget,
    SdgAbsoluteTarget,
    SdgRelativePlanetaryTarget,
    SdgRelativeTarget,
    SdgTargetABC,
    TargetReference,
)

if TYPE_CHECKING:
    from xarray import DataArray, Dataset

TARGET_COLORS = itertools.cycle("gainsboro darkgrey".split())


class IndicatorType(Enum):
    EXO = "Exogenous scenario assumption"
    PART = "Partially endogenous"
    ENDO = "Endogenous model result"
    BOTH = "Can be exo or endo"
    NOT_DESCRIBED = "Please, define IndicatorType (endogenous or exogenous)!"


class SdgParameters(BaseModel):
    """A dataclass that describes the SDG parameters

    Parameters
    ----------
    number : str
        The three part code that defines this parameter
    is_indicator : bool
        by default True
    is_main : bool
        by default False
    is_planetary_boundary : bool
        by default False

    Examples
    --------
    >>> SdgParameters("2.c.1")
    >>> SdgParameters("15.1.1", False, False)
    >>> SdgParameters(number="15.1.1", is_indicator=False, is_main=False)
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    number: str
    is_indicator: bool = True
    is_main: bool = False
    is_planetary_boundary: bool = False
    indicator_type: IndicatorType = IndicatorType.NOT_DESCRIBED
    target_list: list[SdgTargetABC] = Field(default_factory=list)

    @computed_field
    def goal_target(self) -> str:
        split = self.number.split(".")
        return ".".join(split[:-1])

    @computed_field
    def sdg(self) -> str:
        split = self.number.split(".")
        return split[0]

    def __str__(self) -> str:
        """Return the string representation of this object."""
        return f"Original SDG indicator? {self.is_indicator}\nIndicator number: {self.number}"


# A type alias for indicator's equations,
# they are supposed to receive a xarray.Dataset, then proceed with some
# calculation and return any object that can be attached
# to the mutable mapping (array.DataArray, for instance)
IndicatorEquation = Callable[[MutableMapping], Any]


class Indicator(BaseModel):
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

    Notes
    -----
    There is a helping decorator that can be used to register any
    new Indicator, so there is no need to construct them directly
    """

    name: str
    unit: str
    required_variables: set
    sdg_parameters: list[SdgParameters]
    equation: IndicatorEquation = Field(repr=False, exclude=True)
    definition: str | None = None
    weight: str | None = None

    @field_validator("sdg_parameters", mode="before")
    def _validate_sdg_parameters(cls, value):
        if not isinstance(value, list):
            value = [value]
        return value

    def compute(self, data: Dataset) -> DataArray:
        """Compute this it by calling its equation with the provided data.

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
        in the provided data.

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

    def missing_variables(self, data: Dataset) -> set[str]:
        return {r for r in self.required_variables if r not in data}

    def plot(self, data: Dataset) -> None:
        """Plot this indicator (computing it if necessary)."""
        for sdg_param in self.sdg_parameters:
            fig, ax = subplots()
            self.plot_on_ax(data, sdg_param, fig, ax)
            fig.show()

    def plot_on_ax(self, data, sdg_param, fig, ax):
        """Plot on a provided ax."""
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


# The default indicators provided by this package are stored here
default_indicators: dict[str, Indicator] = {}


def dump_indicators_to_json(path: Path):
    """Dump the default indicators to a JSON file

    Parameters
    ----------
    path : Path
        Path to the JSON file
    """
    result = {
        key: json.loads(value.model_dump_json(exclude=["name"]))
        for key, value in default_indicators.items()
    }

    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(result, f, indent=4)


def _get_requirements_from_function(function: IndicatorEquation) -> set[str]:
    """Get the set of variables required to compute a given function.

    It uses regular expressions to get the variables' names from the function's
    source code. It looks for the signature `data["<var_name>"]` to get each
    variable. Notice that it may not support functions with certain complexity,
    but it is always possible to set the requirements manually for those cases.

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

    return {x[1] for x in required_variables}


def register(*, name: str, cls=Indicator, **kwargs):
    """Register an Indicator and the function to compute it.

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
    Decorators are a syntax sugar in Python. In this case, they simplify
    the process of registering new indicators in the dictionary
    `default_indicators`. Use `register` as a function decorator
    providing any additional information about the indicator.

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
    ...     function=compute_food_price,
    ... )
    """

    def actual_decorator(function):
        if "required_variables" not in kwargs:
            kwargs["required_variables"] = _get_requirements_from_function(function)
        default_indicators[name] = cls(name=name, equation=function, **kwargs)

        @wraps(function)
        def wrapper(*args, **kwargs):
            return function(*args, **kwargs)

        return wrapper

    return actual_decorator


@register(
    name="Food Price Index",
    definition="Food Price index for non-energy crops and livestock",
    unit="index (2020 = 1)",
    required_variables={"Price|Agriculture|Non-Energy Crops and Livestock|Index"},
    sdg_parameters=SdgParameters(
        is_indicator=True,
        number="2.c.1",
        is_main=False,
        indicator_type=IndicatorType.ENDO,
        target_list=[
        SdgAbsoluteTarget(2030, 1.0, True, source=TargetReference.SOERGEL_SUBMITTED),
        ],
    ),
)
def _compute_food_price_index(data):
    return data["Price|Agriculture|Non-Energy Crops and Livestock|Index"].copy()


@register(
    name="Livestock Price Index",
    definition="Weighted average price index of livestock",
    unit="index (2020 = 1)",
    required_variables={"Price|Agriculture|Livestock|Index"},
    sdg_parameters=SdgParameters(
        is_indicator=True,
        number="2.c.1",
        is_main=False,
        indicator_type=IndicatorType.ENDO
    ),
)
def _compute_livestock_price_index(data):
    return data["Price|Agriculture|Livestock|Index"].copy()

@register(
    name="Ocean Acidification",
    definition="Average acidity of ocean water",
    unit="pH",
    required_variables={"Price|Agriculture|Livestock|Index"},
    sdg_parameters=SdgParameters(
        is_indicator=True,
        number="2.c.1",
        is_main=False,
        indicator_type=IndicatorType.ENDO
    ),
)
def _compute_livestock_price_index(data):
    return data["Price|Agriculture|Livestock|Index"].copy()


@register(
    name="Non-Energy Crop Price Index",
    definition="Weighted average price index of Non-Energy Crops",
    unit="index (2020 = 1)",
    required_variables={"Price|Agriculture|Non-Energy Crops|Index"},
    sdg_parameters=SdgParameters(
        is_indicator=True,
        number="2.c.1",
        is_main=False,
        indicator_type=IndicatorType.ENDO
    ),
)
def _compute_non_energy_crop_price_index(data):
    return data["Price|Agriculture|Non-Energy Crops|Index"].copy()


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
        is_main=False,
        indicator_type=IndicatorType.ENDO,
        target_list=[
            SdgRelativeTarget(2015, 2030, 1.0, False, source=TargetReference.VV_2022),
        ],
    ),
)
def _compute_share_of_forestland(data):
    return data["Land Cover|Forest"] / data["Land Cover"]


@register(
    name="Forestland",
    definition="Total forest area",
    unit="million ha",
    required_variables={"Land Cover|Forest"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="15",
        is_main=False,
        is_planetary_boundary=True,
        target_list=[
            SdgAbsolutePlanetaryTarget(
                4500.0, is_max_value=False, source=TargetReference.VV_SUBMITTED
            ),
            SdgAbsolutePlanetaryTarget(
                3300.0, is_max_value=False, source=TargetReference.VV_SUBMITTED
            ),
        ],
    ),
)
def _compute_forestland(data):
    return data["Land Cover|Forest"].copy()


@register(
    name="Non-Energy Agricultural Production",
    definition="Food and feed agricultural production",
    unit="million t DM/yr",
    required_variables={
        "Agricultural Production|Non-Energy",
    },
    sdg_parameters=[
        SdgParameters(
            is_indicator=False,
            number="2",
            is_main=False,
            indicator_type=IndicatorType.ENDO,
        ),
        SdgParameters(
            is_indicator=False,
            number="12",
            is_main=False,
            indicator_type=IndicatorType.ENDO,
        ),
    ],       
)
def _compute_non_energy_agricultural_production(data):
    return data["Agricultural Production|Non-Energy"].copy()


@register(
    name="Non-Energy Agricultural Production (per capita)",
    definition="Food and feed agricultural production per capita",
    unit="million t DM/yr/pc",
    required_variables={"Agricultural Production|Non-Energy", "Population"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="2",
        is_main=False,
        IndicatorType=IndicatorType.ENDO
    ),
)
def _compute_non_energy_agricultural_production_pc(data):
    return data["Agricultural Production|Non-Energy"] / data["Population"]


@register(  # It is a Planetary boundary
    name="Cropland",
    definition="Agricultural cropland for food, feed and energy",
    unit="million ha",
    required_variables={
        "Land Cover|Cropland",
    },
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="2",
        is_main=False,
        is_planetary_boundary=True,
        IndicatorType=IndicatorType.ENDO,
        target_list=[
            SdgAbsolutePlanetaryTarget(13.0, source=TargetReference.WILLETT_2019),
        ],
    ),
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
        is_indicator=False,
        number="2",
        is_main=False,
        indicator_type=IndicatorType.ENDO,
    ),
)
def _compute_agricultural_area_share(data):
    return data["Land Cover|Pasture"] + data["Land Cover|Cropland"] / data["Land Cover"]


@register(  # It is a Planetary boundary
    name="Nitrogen use on Cropland",
    definition="Total nitrogen inputs on agriculture",
    unit="Tg N/yr",
    required_variables={
        "Fertilizer Use|Nitrogen",
    },
    sdg_parameters=[
        SdgParameters(
            is_indicator=False,
            number="15",
            is_main=False,
            is_planetary_boundary=True,
            indicator_type=IndicatorType.ENDO,
            target_list=[
                SdgAbsolutePlanetaryTarget(62.0, source=TargetReference.VV_SUBMITTED),
                SdgAbsolutePlanetaryTarget(82.0, source=TargetReference.VV_SUBMITTED),
            ],
        ),
    ],
)
def _compute_nitrogen_use(data):
    return data["Fertilizer Use|Nitrogen"].copy()


@register(  # It is a Planetary boundary
    name="Global Mean Temperature Increase",
    definition="Global Mean Temperature Increase (GMTI) since pre-industrial era",
    unit="°C",
    required_variables={
        "Temperature|Global Mean",
    },
    sdg_parameters=[
        SdgParameters(
            is_indicator=False,
            number="13",
            is_main=True,
            is_planetary_boundary=True,
            indicator_type=IndicatorType.ENDO,
            target_list=[
                SdgAbsolutePlanetaryTarget(
                    1.75, source=TargetReference.UN_2015, main_target_for_sdg=13
                ),
                SdgAbsolutePlanetaryTarget(1.5, source=TargetReference.UN_2015),
            ],
        ),
    ],
)
def _compute_global_mean_temperature_increase(data):
    return data["Temperature|Global Mean"].copy()


@register(  # It is a Planetary boundary
    name="Water Consumption",
    definition="Water Withdrawal for electricity, industrial, irrigation and municipal use",
    unit="km3/yr",
    required_variables={
        "Water Withdrawal",
    },
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="6",
        is_main=False,
        is_planetary_boundary=True,
        indicator_type=IndicatorType.ENDO,
        target_list=[
            SdgAbsolutePlanetaryTarget(2500.0, source=TargetReference.WILLETT_2019),
            SdgAbsolutePlanetaryTarget(4000.0, source=TargetReference.VV_SUBMITTED),
            SdgAbsolutePlanetaryTarget(6000.0, source=TargetReference.VV_SUBMITTED),
        ],
    ),
)
def _compute_water_withdrawal(data):
    return data["Water Withdrawal"].copy()


@register(  # It is a Planetary boundary
    name="Agricultural water use",
    definition="Water Withdrawal for irrigation",
    unit="km3/yr",
    required_variables={
        "Water Withdrawal|Irrigation",
    },
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="6",
        is_main=False,
        is_planetary_boundary=True,
        target_list=[
            SdgAbsolutePlanetaryTarget(2800.0, source=TargetReference.SOERGEL_2021),
        ],
    ),
)
def _compute_agricultural_water(data):
    return data["Water Withdrawal|Irrigation"].copy()


@register(
    name="Electricity Access (share)",
    definition="Share of population with electricity access",
    unit="%",
    required_variables={"Population|Electricity Access", "Population"},
    sdg_parameters=[
        SdgParameters(
        is_indicator=True,
        number="7.1.1",
        is_main=True,
        indicator_type=IndicatorType.BOTH,
        target_list=[
            SdgAbsoluteTarget(
                2030,
                1,
                False,
                source=TargetReference.VV_2022,
                ),
            ],
        ),
        SdgParameters(
        is_indicator=False,
        number="1",
        is_main=False,
        indicator_type=IndicatorType.BOTH,
        target_list=[
            SdgAbsoluteTarget(
                2030,
                1,
                False,
                source=TargetReference.VV_2022,
                ),
            ],
        ),
    ],
)
def _compute_proportion_of_population_with_access_to_electricity(data):
    return data["Population|Electricity Access"] / data["Population"]


@register(
    name="Primary Energy intensity (per US$)",
    definition="Primary energy per unit of GDP PPP",
    unit="EJ/billion US$2010",
    required_variables={"Primary Energy", "GDP|PPP"},
    sdg_parameters=SdgParameters(
        is_indicator=True,
        number="7.3.1",
        is_main=False,
        indicator_type=IndicatorType.ENDO,
    ),
)
def _compute_primary_energy_intensity(data):
    return data["Primary Energy"] / data["GDP|PPP"]


@register(
    name="Carbon price",
    definition="CO2 emission price",
    unit="US$2010/t CO2",
    required_variables={"Price|Carbon"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="7",
        is_main=False,
        indicator_type=IndicatorType.ENDO,
    ),
)
def _compute_co2_price(data):
    return data["Price|Carbon"].copy()


@register(
    name="Bioenergy cropland (share)",
    definition="Bioenergy cropland in relation to total land area",
    unit="%",
    required_variables={"Land Cover|Cropland|Energy Crops", "Land Cover"},
    sdg_parameters=[
        SdgParameters(
            is_indicator=False,
            number="2",
            is_main=False,
            indicator_type=IndicatorType.ENDO
        ),
        SdgParameters(
            is_indicator=False,
            number="7",
            is_main=False,
            indicator_type=IndicatorType.ENDO
        ),
    ],
)
def _compute_bioenergy_land_use_share(data):
    return data["Land Cover|Cropland|Energy Crops"] / data["Land Cover"]


@register(
    name="Growth rate of GDP per capita",
    definition="GDP/cap (PPP) growth rate",
    unit="%",
    required_variables={"GDP|PPP", "Population"},
    sdg_parameters=SdgParameters(
        is_indicator=True,
        number="8.1.1",
        is_main=False,
        indicator_type=IndicatorType.EXO,
    ),
)
def _compute_gdp_growth_per_capita(data):
    return (data["GDP|PPP"] / data["Population"]).diff("Time")


@register(
    name="GDP intensity (per Mt CO2-equiv emission)",
    definition="Gross Domestic Product per Mt CO2-equiv emission",
    unit="billion US$2010/Mt CO2-equiv",
    required_variables={"GDP|PPP", "Emissions|Kyoto Gases"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="9",
        is_main=False,
        indicator_type=IndicatorType.ENDO,
    ),
)
def _compute_gdp_emission_intensity(data):
    return data["GDP|PPP"] / data["Emissions|Kyoto Gases"]


@register(
    name="Coal in energy mix (share)",
    definition="Share of coal in energy mix",
    unit="%",
    required_variables={"Primary Energy|Coal", "Primary Energy"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="9",
        is_main=False,
        indicator_type=IndicatorType.ENDO,
    ),
)
def _share_of_coal_in_energy_mix(data):
    return data["Primary Energy|Coal"] / data["Primary Energy"]


# @register(  # rate is not possible because there is no total material consumption
#     name="Material recycling rate (plastics and chemicals)",
#     unit="Mt/year",
#     required_variables={"Material recycling|Chemicals",
#                         "Material recycling|Plastics"},
#     sdg_parameters=[
#         SdgParameters(
#             is_indicator=False,
#             number="11",
#             is_main=False,
#         ),
#         SdgParameters(
#             is_indicator=True,
#             number="12.5.1",
#             is_main=True,
#         ),
#     ],
# )
# def _compute_material_recycling_rate(data):
#     return (
#         data["Material recycling|Chemicals"]
#         + data["Material recycling|Plastics"]
#     )


@register(
    name="Material recycling (plastics)",
    definition="Recycled plastic",
    unit="Mt/year",
    required_variables={"Material recycling|Plastics"},
    sdg_parameters=[
        SdgParameters(
            is_indicator=False,
            number="11",
            is_main=False,
            indicator_type=IndicatorType.PART,
        ),
        SdgParameters(
            is_indicator=False,
            number="12",
            is_main=False,
            indicator_type=IndicatorType.PART,
        ),
    ],
)
def _compute_plastics_recycling(data):
    return data["Material recycling|Plastics"].copy()


@register(
    name="Material recycling (chemicals)",
    definition="Recycled chemicals",
    unit="Mt/year",
    required_variables={"Material recycling|Chemicals"},
    sdg_parameters=[
        SdgParameters(
            is_indicator=False,
            number="11",
            is_main=False,
            indicator_type=IndicatorType.PART,
        ),
        SdgParameters(
            is_indicator=False,
            number="12",
            is_main=False,
            indicator_type=IndicatorType.PART,
        ),
    ],
)
def _compute_chemicals_recycling(data):
    return data["Material recycling|Chemicals"].copy()


@register(
    name="Urban Population (share)",
    definition="Share of population living in urban areas",
    unit="%",
    required_variables={
        "Population|Urban",
        "Population",
    },
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="11",
        is_main=False,
    ),
)
def _compute_share_of_urban_population(data):
    return data["Population|Urban"] / data["Population"]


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
        indicator_type=IndicatorType.EXO,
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
            indicator_type=IndicatorType.PART, 
            target_list=[
                SdgAbsoluteTarget(2030, 1.0, is_max_value=True, source=TargetReference.UN_2024),
            ],
        ),
        SdgParameters(
            is_indicator=False,
            number="1",
            is_main=False,
            indicator_type=IndicatorType.PART,
            target_list=[
                SdgAbsoluteTarget(2030, 1.0, is_max_value=True, source=TargetReference.UN_2024),
            ],
        ),
        SdgParameters(
            is_indicator=False,
            number="3",
            is_main=False,
            indicator_type=IndicatorType.PART,
            target_list=[
                SdgAbsoluteTarget(2030, 1.0, is_max_value=True, source=TargetReference.UN_2024),
            ],
        ),
    ],
)
def _compute_drinking_water_(data):
    return (data["Population|Drinking Water Access"] / data["Population"])*100


@register(
    name="Energy demand for public transport (per capita)",
    definition="Per capita energy demand for public transport",
    unit="EJ/yr/pc",
    required_variables={"Final Energy|Transportation|Passenger", "Population"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="11",
        is_main=False,
        indicator_type=IndicatorType.ENDO,
    ),
)
def _compute_energy_demand_public_transport_pc_(data):
    return data["Final Energy|Transportation|Passenger"] / data["Population"]


@register(
    name="GHG emissions",
    definition="GHG emissions and sink",
    unit="Mt CO2-equiv/yr",
    required_variables={
        "Emissions|Kyoto Gases"
    },  # make sure that this already represent net emissions!!!
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="13",
        is_main=False,
        indicator_type=IndicatorType.ENDO,
        target_list=[
            SdgAbsoluteTarget(2030, 3100, source=TargetReference.SOERGEL_2021),
            SdgAbsoluteTarget(2030, 1000, source=TargetReference.SOERGEL_2021),
        ],
    ),
)
def _compute_net_ghg_emissions_(data):
    return data["Emissions|Kyoto Gases"].copy()


@register(
    name="Net GHG emissions (per capita)",
    definition="GHG emissions and sink per capita",
    unit="Mt CO2-equiv/yr/pc",
    required_variables={
        "Emissions|Kyoto Gases",
        "Population",
    },  # make sure that this already represent net emissions!!!
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="13",
        is_main=False,
        indicator_type=IndicatorType.ENDO,
    ),
)
def _compute_net_ghg_emissions_pc_(data):
    return data["Emissions|Kyoto Gases"] / data["Population"]


@register(
    name="Energy Demand",
    definition="Total final energy demand",
    unit="EJ/yr",
    required_variables={"Final Energy"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="13",
        is_main=False,
        indicator_type=IndicatorType.ENDO,
    ),
)
def _compute_energy_demand(data):
    return data["Final Energy"].copy()


@register(
    name="Energy Demand (per capita)",
    definition="Total final energy demand per capita",
    unit="EJ/yr/pc",
    required_variables={"Final Energy", "Population"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="13",
        is_main=False,
        indicator_type=IndicatorType.ENDO,
    ),
)
def _compute_energy_demand_pc(data):
    return data["Final Energy"] / data["Population"]


@register(
    name="Sanitation Access (share)",
    definition="Proportion of population using safely managed drinking water services",
    unit="%",
    required_variables={"Population|Sanitation Acces", "Population"},
    sdg_parameters=[
        SdgParameters(
            is_indicator=True,
            number="6.2.1",
            is_main=True,
            indicator_type=IndicatorType.BOTH,
            target_list=[
                SdgAbsoluteTarget(
                    2030,
                    1.0,
                    is_max_value=False,
                    source=TargetReference.VV_2022,
                    main_target_for_sdg=6,
                )
            ],
        ),
        SdgParameters(
            is_indicator=False,
            number="1",
            is_main=False,
            indicator_type=IndicatorType.BOTH,
            target_list=[
                SdgAbsoluteTarget(
                    2030,
                    1.0,
                    is_max_value=False,
                    source=TargetReference.VV_2022,
                )
            ],
        ),
    ],
)
def _share_of_pop_sanitation_access(data):
    return data["Population|Sanitation Acces"] / data["Population"]


# @register(
#     name="Electricity Access (share)",
#     definition="Share of population with electricity access",
#     unit="%",
#     required_variables={"Population|Electricity Access", "Population"},
#     sdg_parameters=SdgParameters(
#         is_indicator=True,
#         number="7.1.1",
#         is_main=True,
#         indicator_type=IndicatorType.BOTH,
#         target_list=[
#             SdgAbsoluteTarget(
#                 2030, 1.0, source=TargetReference.VV_2022, main_target_for_sdg=7
#             ),
#         ],
#     ),
# )
# def _share_of_pop_electricity_access(data):
#     return data["Population|Electricity Access"] / data["Population"]


# @register(  # made up indicator without all required data variables
#     name="Population with decent access to electricity",
#     definition="Share of population with electricity access",
#     unit="%",
#     required_variables={"Population|Electricity Access", "Population"},
#     sdg_parameters=SdgParameters(
#         is_indicator=False,
#         number="7",
#         is_main=True,
#         target_list=[
#             SdgAbsoluteTarget("van Vuuren et al. 2022", 2030, 1.0),
#         ],
#     ),
# )
# def _share_decent_access_electricity(data):
#     return data["Population|Electricity Access"] / data["Population"]


# "Population with decent access to modern energy services (cooking, heating, cooling…)"
# "Population with decent access to electricity (lowest between 33 and 30)"


@register(
    name="Solid Fuels (share)",
    definition="Share of population relying on solid fuels",  # for cooking?
    unit="%",
    required_variables={"Population|Electricity Access", "Population"},
    sdg_parameters=SdgParameters(
        is_indicator=True,
        number="7.1",
        is_main=False,
        indicator_type=IndicatorType.ENDO,
        target_list=[
            SdgAbsoluteTarget(2030, 0.0, source=TargetReference.VV_2022),
        ],
    ),
)
def _share_of_pop_solid_fuels(data):
    return data["Population|Electricity Access"] / data["Population"]


@register(
    name="Food waste (share)",
    definition="Food waste per capita by food demand per capita",
    unit="%",
    required_variables={"Food Demand", "Food Waste|Per capita"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="12",
        is_main=False,
        indicator_type=IndicatorType.EXO,
        target_list=[
            SdgAbsoluteTarget(2030, 0.15, source=TargetReference.VV_2022),
        ],
    ),
)
def _share_of_food_waste_share(data):
    return data["Food Waste|Per capita"] / data["Food Demand"]


@register(
    name="Food Waste (per capita)",
    definition="Amount of food (agriculture and livestock) per capita that is disposed and not consumed",
    unit="kcal/cap/day",
    required_variables={"Food Waste|Per capita"},
    sdg_parameters=[
        SdgParameters(
            is_indicator=True,
            number="12.3.1",
            is_main=True,
            indicator_type=IndicatorType.EXO,
            target_list=[
                SdgRelativeTarget(
                    2015,
                    2030,
                    0.5,
                    source=TargetReference.UN_2024,
                    main_target_for_sdg=12,
                ),
                SdgAbsoluteTarget(2030, 450.0, source=TargetReference.SOERGEL_2021),
            ],
        )
    ],
)
def _share_of_food_waste_per_capita(data):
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
        indicator_type=IndicatorType.ENDO,
        target_list=[
            SdgAbsolutePlanetaryTarget(1.9, source=TargetReference.VV_SUBMITTED),
            SdgAbsolutePlanetaryTarget(2.6, source=TargetReference.VV_SUBMITTED),
        ],
    ),
)
def _radiative_forcing(data):
    return data["Forcing"].copy()


@register(
    name="Water scarcity (area)",
    definition="Area under water scarcity",
    unit="million ha",
    required_variables={"Water Scarcity|Area"},
    sdg_parameters=SdgParameters(
        is_indicator=True,
        number="6.4.2",
        is_main=False,
        indicator_type=IndicatorType.ENDO,
        target_list=[
            SdgRelativeTarget(2015, 2030, 1.0, source=TargetReference.VV_2022),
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
        is_main=False,
        indicator_type=IndicatorType.ENDO,
    ),
)
def _population_water_scarcity(data):
    return data["Water Scarcity|Population"].copy()


@register(
    name="Risk of Hunger",
    definition="Number of people at risk of hunger",
    unit="million",
    required_variables={"Population|Risk of Hunger"},
    sdg_parameters=[
        SdgParameters(
            is_indicator=True,
            number="2.1",
            is_main=True,
            IndicatorType=IndicatorType.PART,
            target_list=[
                SdgAbsoluteTarget(
                    2030,
                    0.0,
                    source=TargetReference.VV_2022,
                    main_target_for_sdg=2,
                )
            ],
        ),
        SdgParameters(
            is_indicator=False,
            number="3",
            is_main=False,
            IndicatorType=IndicatorType.PART,
            target_list=[
                SdgAbsoluteTarget(
                    2030,
                    0.0,
                    source=TargetReference.VV_2022,
                ),
            ],
        ),
    ],
)
def _population_risk_hunger(data):
    return data["Population|Risk of Hunger"].copy()


# remember to create a template for the SDG tool to be used in the RT. I only need variable name and unit for it


@register(
    name="Gini Inequality Index",
    definition="Gini coefficient",
    unit="index",
    required_variables={"Inequality index|Gini"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="10",
        is_main=True,
        indicator_type=IndicatorType.EXO,
        target_list=[
            SdgRelativeTarget(
                2015,
                2030,
                1.0,
                source=TargetReference.VV_2022,
                main_target_for_sdg=10,
            ),
        ],
    ),
)
def _gini(data):
    return data["Inequality index|Gini"].copy()


@register(
    name="Under 5 Mortality rate",
    definition="Child mortality of under 5",
    unit="million",
    required_variables={"Population|Child Mortality"},
    sdg_parameters=SdgParameters(
        is_indicator=True,
        number="3.2.1",
        is_main=True,
        indicator_type=IndicatorType.PART, 
        # target_list=[  ##Target is not in the same unit as IMAGE variable
        #     SdgAbsoluteTarget(25, 2030, source = TargetReference.UN_2024, main_target_for_sdg = True),
        # ],
    ),
)
def _child_mortality(data):
    return data["Population|Child Mortality"].copy()


@register(
    name="Industrial CO2 Emissions intensity (per US$)",
    definition="Industry and Industrial Processes CO2 emission per unit of value added",
    unit="Mt CO2/yr/US$",  # double check
    required_variables={
        "Emissions|CO2|Industry and Industrial Processes",
        "GDP|PPP",
    },
    sdg_parameters=SdgParameters(
        is_indicator=True,
        number="9.4.1",
        is_main=False,
        indicator_type=IndicatorType.ENDO
    ),
)
def _co2_industry_emiss_intensity(data):
    return data["Emissions|CO2|Industry and Industrial Processes"] / data["GDP|PPP"]


@register(
    name="BII (plants)",
    definition="Terrestrial Biodiversity Intactness Index for plants (based on land use)",
    unit="%",
    required_variables={"Terrestrial Biodiversity|BII"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="15.5",
        is_main=False,
        is_planetary_boundary=True,
        indicator_type=IndicatorType.ENDO,
        target_list=[
            SdgRelativePlanetaryTarget(2015, 1, source=TargetReference.UN_2024),
            SdgAbsolutePlanetaryTarget(0.8, source=TargetReference.SOERGEL_2021),
        ],
    ),
)
def _bii(data):
    return data["Terrestrial Biodiversity|BII"].copy()


@register(
    name="MSA (plants)",
    definition="Terrestrial Biodiversity for plants - Mean Species Abundance (based on land use, nitrogen deposition and climate change)",
    unit="%",
    required_variables={"Terrestrial Biodiversity|MSA|Plants"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="15.5",
        is_main=True,
        is_planetary_boundary=True,
        indicator_type=IndicatorType.ENDO,
        target_list=[
            SdgRelativePlanetaryTarget(2015, 1, source=TargetReference.UN_2024),
            SdgAbsolutePlanetaryTarget(
                0.55, source=TargetReference.VV_SUBMITTED, main_target_for_sdg=15
            ),
            SdgAbsolutePlanetaryTarget(0.90, source=TargetReference.VV_SUBMITTED),
        ],
    ),
)
def _msa(data):
    return data["Terrestrial Biodiversity|MSA|Plants"].copy()


@register(
    name="Natural Land (share)",
    definition="Share of natural land cover as natural forest (not plantation) and natural other land",
    unit="%",
    required_variables={
        "Land Cover|Forest|Natural Forest",
        "Land Cover|Other Natural Land",
        "Land Cover",
    },
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="15",
        is_main=False,
        indicator_type=IndicatorType.ENDO,
    ),
)
def _natural_land(data):
    return (
        data["Land Cover|Forest|Natural Forest"] + data["Land Cover|Other Natural Land"]
    ) / data["Land Cover"]


@register(
    name="Consumption (per capita)",
    definition="Consumption per capita",
    unit="US$/pc",
    required_variables={"Consumption", "Population"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="1",
        is_main=False,
        indicator_type=IndicatorType.EXO,

    ),
)
def _consumption_pc(data):
    return data["Consumption"] / data["Population"]


@register(
    name="Stratospheric Ozone",
    definition="Tropospheric Ozone Forcing",
    unit="W/m2",
    required_variables={"Forcing|Tropospheric Ozone"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="13",
        is_main=False,
        is_planetary_boundary=True,
        indicator_type=IndicatorType.ENDO,
        # target_list=[
        #     SdgAbsolutePlanetaryTarget(
        #         276, source=TargetReference.VV_SUBMITTED),  #VV target is not expressed as W/m2
        # ],
    ),
)
def _ozone(data):
    return data["Forcing|Tropospheric Ozone"].copy()


@register(
    name="Water nitrogen concentration",
    definition="Nitrogen concentration on water",
    unit="mg N/l",
    required_variables={"Water Quality|Nitrogen Concentration"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="14",
        is_main=False,
        is_planetary_boundary=True,
        indicator_type=IndicatorType.ENDO,
    ),
)
def _nitrogen(data):
    return data["Water Quality|Nitrogen Concentration"].copy()


@register(
    name="Water phosphorus concentration",
    definition="Phosphorus concentration on water",
    unit="mg P/l",
    required_variables={"Water Quality|Phosphorus Concentration"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="14",
        is_main=False,
        is_planetary_boundary=True,
        indicator_type=IndicatorType.ENDO,
    ),
)
def _phosphorus(data):
    return data["Water Quality|Phosphorus Concentration"].copy()


# @register(  # data variables form IMAGE not ready
#     name="People Below International Poverty Line (share)",
#     definition="",
#     unit="%",
#     required_variables={
#         ""},
#     sdg_parameters=SdgParameters(
#         is_indicator=True, number="1.1.1", is_main=True,
#         target_list=[
#             SdgAbsoluteTarget(TargetReference.UN_2024, 2030, 0),
#         ],
#     ),
# )
# def _international_poverty(data):
#     return data[""].copy()


# @register(  # data variables form IMAGE not ready
#     name="People Below National Poverty Line (share)",
#     definition="",
#     unit="%",
#     required_variables={
#         ""},
#     sdg_parameters=SdgParameters(
#         is_indicator=True, number="1.2.1", is_main=True,
#         target_list=[
#             SdgRelativeTarget(2015, 2030, 0.5, source = TargetReference.UN_2024)
#         ]),
# )
# def _international_poverty(data):
#     return data[""].copy()


# @register(  # it is not a variable available in IMAGE
#     name="Decent Energy Access (share)",
#     definition="Share of population with electricity access",
#     unit="%",
#     required_variables={""},
#     sdg_parameters=[
#         SdgParameters(
#             is_indicator=False,
#             number="1",
#             is_main=False,
#         ),
#         SdgParameters(
#             is_indicator=False,
#             number="7",
#             is_main=False,
#         )
#     ],
# )
# def _share_of_pop_decent_energy_access(data):
#     return data[""] / data[""]


@register(
    name="Sanitation Access (population)",
    definition="Population with sanitation access",
    unit="million",
    required_variables={"Population|Sanitation Acces"},
    sdg_parameters=[
        SdgParameters(
            is_indicator=False,
            number="6",
            is_main=False,
            target_list=[
                SdgRelativeTarget(2030, 2030, 1.0, source=TargetReference.VV_2022),
            ],
        ),
    ],
)
def _pop_sanitation_access(data):
    return data["Population|Sanitation Acces"].copy()


@register(
    name="Industry Value Added per GDP per capita (share)",
    definition="Manufacturing value added as a proportion of GDP and per capita.",
    unit="%",
    required_variables={"Value Added|Industry", "GDP|PPP", "Population"},
    sdg_parameters=[
        SdgParameters(
            is_indicator=True,
            number="9.2.1",
            is_main=False,
            indicator_type=IndicatorType.EXO,
        ),
    ],
)
def _share_industry_gdp_pc(data):
    return (data["Value Added|Industry"] / data["Population"]) / (
        data["GDP|PPP"] / data["Population"]
    )


@register(
    name="Electricity and Hydrogen Industrial Energy Demand (share)",
    definition="Share of final energy from electricity and hydrogen in industry",
    unit="%",
    required_variables={
        "Final Energy|Industry|Hydrogen",
        "Final Energy|Industry|Electricity",
        "Final Energy|Industry",
    },
    sdg_parameters=[
        SdgParameters(
            is_indicator=False,
            number="9",
            is_main=True,
            indicator_type=IndicatorType.ENDO,         
            target_list=[
                SdgAbsoluteTarget(
                    2030,
                    0.35,
                    is_max_value=False,
                    source=TargetReference.SOERGEL_2021,
                    main_target_for_sdg=9,
                ),
                SdgAbsoluteTarget(
                    2050,
                    0.70,
                    is_max_value=False,
                    source=TargetReference.SOERGEL_2021),
            ],
        ),
    ],
)
def _share_electricity_hydrogen_industry(data):
    return (
        data["Final Energy|Industry|Hydrogen"]
        + data["Final Energy|Industry|Electricity"]
    ) / data["Final Energy|Industry"]


@register(
    name="CH4 and N2O AFOLU emissions",
    definition="GHG emissions and sink",
    unit="Gt CO2-equiv/yr",
    required_variables={"Emissions|CH4|AFOLU", "Emissions|N2O|AFOLU"},
    sdg_parameters=SdgParameters(
        is_indicator=False,
        number="13",
        is_main=False,
        is_planetary_boundary=True,
        indicator_type=IndicatorType.ENDO,
        target_list=[
            SdgAbsolutePlanetaryTarget(4.7, source=TargetReference.WILLETT_2019),
            SdgAbsolutePlanetaryTarget(5.4, source=TargetReference.WILLETT_2019),
        ],
    ),
)
def _compute_ch4_n2o_afolu(data):
    return (
        data["Emissions|CH4|AFOLU"] * 56 * 0.001
        + data["Emissions|N2O|AFOLU"] * 280 * 0.000001
    )


def get_requirements_intersection(
    name: str, indicators: MutableMapping | None = None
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
    return result  # type: ignore


def count_necessary_figures(indicators: dict) -> int:
    count = 0
    for indicator in indicators.values():
        for _ in indicator.sdg_parameters:
            count += 1
    return count


def plot_all(sdg_data: Dataset, fig_file_name: str | None = None):
    """Plot all indicators in a given container.

    Parameters
    ----------
    sdg_data : Dataset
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
