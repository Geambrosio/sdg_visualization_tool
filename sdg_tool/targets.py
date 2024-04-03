from abc import ABC, abstractmethod
from dataclasses import dataclass

import numpy as np
import xarray as xr


class SdgTargetABC(ABC):
    @abstractmethod
    def calc_target(self, indicator: xr.DataArray) -> xr.DataArray:
        pass


@dataclass
class SdgAbsoluteTarget(SdgTargetABC):
    """
    A dataclass that describes the SDG targets on absolute values
    """

    source: str
    target_year: int
    target_goal: float
    is_max_value: bool = True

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
        return "Target source: {}".format(self.source)


@dataclass
class SdgRelativeTarget(SdgTargetABC):
    """
    A dataclass that describes the SDG targets depending on their own values.

    Attributes:
        source (str): The source of the target.
        base_year (int): The base year for the target calculation.
        target_year (int): The target year for the target calculation.
        target_goal (float): The target goal for the target calculation.
        is_max_value (bool, optional): Flag indicating whether the target is based on the maximum value.
          i.e., the indicator value is acceptable while below it. Defaults to True.
    """

    source: str
    base_year: int
    target_year: int
    target_goal: float
    is_max_value: bool = True

    def calc_target(self, indicator: xr.DataArray) -> xr.DataArray:
        """
        Calculates the target based on the indicator data.

        Args:
            indicator (xr.DataArray): The indicator data.

        Returns:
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
        return "Target source: {}".format(self.source)
