from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum

import numpy as np
import xarray as xr


class SdgTargetABC(ABC):
    @abstractmethod
    def calc_target(self, indicator: xr.DataArray) -> xr.DataArray:
        pass


class TargetReference(str, Enum):
    WILLETT_2019 = "Willett et al. 2019. https://doi.org/10.1016/S0140-6736(18)31788-4"
    UN_2015 = "United Nations 2015. https://unfccc.int/files/essential_background/convention/application/pdf/english_paris_agreement.pdf"
    VV_2022 = "van Vuuren et al. 2022. https://doi.org/10.1016/j.oneear.2022.01.003"
    UN_2024 = "United Nations 2024. https://unstats.un.org/sdgs/indicators/Global-Indicator-Framework-after-2024-refinement-English.pdf"
    VV_SUBMITTED = "van Vuuren et al. (under review) - Planetary Boundaries"
    SOERGEL_2021 = "Soergel et al. 2021. https://doi.org/10.1038/s41558-021-01098-3"
    SOERGEL_2024 = "Soergel et al. 2024 - https://doi.org/10.1088/1748-9326/ad80af"
    IEA_2020 = "International Energy Agency 2020. https://www.iea.org/reports/iron-and-steel-technology-roadmap"
    SHARROW_2022 = "Sharrow et al. 2022. https://www.thelancet.com/journals/langlo/article/PIIS2214-109X(21)00515-5"
    NOT_DESCRIBED = "Please, define TargetReference!"

    def __str__(self) -> str:
        return self.value


class PlanetaryBoundary(str, Enum):
    PB = "Planetary boundary:"
    PUZ = "Planetary uncertainty zone:"
    T2030 = "From 2030:"
    T2050 = "From 2050:"
    T2100 = "From 2100:"

    def __str__(self) -> str:
        return self.value


@dataclass
class SdgAbsoluteTarget(SdgTargetABC):
    """A dataclass that describes the SDG targets on absolute values."""

    target_year: int
    target_goal: float
    is_max_value: bool = True
    source: TargetReference = TargetReference.NOT_DESCRIBED
    main_target_for_sdg: int | None = None
    boundary_description: PlanetaryBoundary | None = None

    def calc_target(self, indicator: xr.DataArray) -> xr.DataArray:
        result = (
            xr.zeros_like(indicator)
            .where(indicator.Time >= self.target_year, np.nan)
            .where(
                indicator.Time < self.target_year,
                self.target_goal,
            )
        )

        return result

    def __str__(self):
        return f"Target source: {self.source}"


@dataclass
class SdgRelativeTarget(SdgTargetABC):
    """
    A dataclass that describes the SDG targets depending on their own values.

    Attributes
    ----------
        source (str): The source of the target.
        base_year (int): The base year for the target calculation.
        target_year (int): The target year for the target calculation.
        target_goal (float): The target goal for the target calculation.
        is_max_value (bool, optional): Flag indicating whether the target is based on the maximum value. Set to True if values below the target mean target is met.
          i.e., the indicator value is acceptable while below it. Defaults to True.
    """

    base_year: int
    target_year: int
    target_goal: float
    is_max_value: bool = True
    source: TargetReference = TargetReference.NOT_DESCRIBED
    main_target_for_sdg: int | None = None
    boundary_description: PlanetaryBoundary | None = None

    def calc_target(self, indicator: xr.DataArray) -> xr.DataArray:
        """
        Calculates the target based on the indicator data.

        Args:
            indicator (xr.DataArray): The indicator data.

        Returns
        -------
            xr.DataArray: The calculated target.
        """
        result = (
            xr.zeros_like(indicator)
            .where(indicator.Time >= self.target_year, np.nan)
            .where(
                indicator.Time < self.target_year,
                indicator.sel(Time=self.base_year, drop=True) * self.target_goal,
            )
        )

        return result

    def __str__(self):
        return f"Target source: {self.source}"


@dataclass
class SdgAbsolutePlanetaryTarget(SdgTargetABC):
    """
    A dataclass that describes the SDG targets on absolute values
    """

    target_goal: float
    is_max_value: bool = True
    source: TargetReference = TargetReference.NOT_DESCRIBED
    main_target_for_sdg: int | None = None
    boundary_description: PlanetaryBoundary | None = None

    def calc_target(self, indicator: xr.DataArray) -> xr.DataArray:
        result = xr.zeros_like(indicator) + self.target_goal
        return result

    def __str__(self):
        return f"Reference: {self.source}"


@dataclass
class SdgRelativePlanetaryTarget(SdgTargetABC):
    """
    A dataclass that describes the SDG targets on absolute values
    """

    base_year: int
    target_goal: float
    is_max_value: bool = True
    source: TargetReference = TargetReference.NOT_DESCRIBED
    main_target_for_sdg: int | None = None
    boundary_description: PlanetaryBoundary | None = None

    def calc_target(self, indicator: xr.DataArray) -> xr.DataArray:
        result = xr.zeros_like(indicator) + (indicator.sel(Time=self.base_year, drop=True) * self.target_goal)
        return result

    def __str__(self):
        return f"Reference: {self.source}"
