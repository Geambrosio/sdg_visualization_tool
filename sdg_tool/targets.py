from dataclasses import dataclass
from abc import ABC, abstractmethod


class SdgTargetABC(ABC):
    @abstractmethod
    def calc_target(self, indicator):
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

    def calc_target(self, indicator):
        return (self.target_year, self.target_goal)

    def __str__(self):
        return "Target source: {}".format(self.source)


@dataclass
class SdgRelativeTarget(SdgTargetABC):
    """
    A dataclass that describes the SDG targets depending on their own values
    """

    source: str
    base_year: int
    target_year: int
    target_goal: float
    is_max_value: bool = True

    def calc_target(self, indicator):
        return (
            self.target_year,
            float(indicator.sel(Time=self.base_year)) * self.target_goal,
        )

        #### NOTE ####
        """
        Some targets are calculated differently for world and regions. for instance, Nitrogen target in REMIND-MAgPIE from Bjorn has the value ogf 90Mt N/yr, which I suppose is an absolute target at global level (all their data is shown at the global level)
        """

    def __str__(self):
        return "Target source: {}".format(self.source)
