import weakref
from dataclasses import dataclass, field
from typing import Callable, ClassVar

import matplotlib.pyplot as plt


@dataclass
class SdgParameters:
    number: str
    is_indicator: bool = True
    is_main: bool = False
    goal_target: str = ""
    sdg: str = ""

    def __post_init__(self):
        splitted = self.number.split(".")
        if not self.goal_target: # se não tiver sido definido na inicialização, obtemos agora automaticamente
            self.goal_target = ".".join(splitted[:-1])
        if not self.sdg:# se não tiver sido definido na inicialização, obtemos agora automaticamente
            self.sdg = splitted[0]

    def __str__(self):  # personalizar a representação da string
        return f"Original SDG indicator? {self.is_indicator}\nIndicator number: {self.number}"

@dataclass
class IndicatorBase:
    name: str
    unit: str
    required_variables: set
    equation: Callable
    sdg_parameters: SdgParameters
    targets: list = field(default_factory=list)


class Indicator(IndicatorBase):
    
    def compute(self, data):
        # TODO: testar se required_variables estão disponíveis
        result = self.equation(data)
        result.attrs["long_name"] = self.name
        result.attrs["units"] = self.unit
        return result

    def plot(self, data):
        fig, ax = plt.subplots()
        self.compute(data).sel(Region="World", Model="IMAGE 3.2").plot(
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

@dataclass
class IndicatorListed(Indicator):
    # Um dicionário que armazenará todas as instancias de indicador
    instances: ClassVar[dict] = {}

    def __post_init__(self):
        # toda vez que criamos um indicador, ele é adicionado ao dicionário
        # usamos referência fraca para que ele seja apagado do dicionário
        # caso deletado em outro lugar da aplicação
        self.__class__.instances[self.name] = weakref.proxy(self)

    def show_requirements_intersection(self) -> str:
        for name, indicator in self.instances.items():
            if name == self.name:
                continue
            intersection = self.required_variables.intersection(
                indicator.required_variables
            )
            if intersection:
                print(f"{name} | {intersection}")
    
    @classmethod
    def plot_all(cls, data):
        for indicator in cls.instances.values():
            indicator.plot(data)

def compute_food_price(data):
    return data["Price|Agriculture|Non-Energy Crops|Index"].copy()

food_price_indicator = IndicatorListed(
    name="Food Price",
    unit="index (2010 = 1)", # um indice tem que ficar entre zero e 1 (pensamento para teste)
    required_variables={"Price|Agriculture|Non-Energy Crops|Index"},
    equation=compute_food_price,
    sdg_parameters=SdgParameters(is_indicator=True, number="2.c.1"),
)

def compute_forest_area(data):
    return data["Land Cover|Forest"].copy()

forest_area = IndicatorListed(
    name="Forest Area",
    unit="million ha",
    required_variables={"Land Cover|Forest"},
    equation=compute_forest_area,
    sdg_parameters=SdgParameters(is_indicator=False, number="15.1.1"),
)

def compute_forest_area_share(data):
    return data["Land Cover|Forest"] / data["Land Cover"]

forest_area_share = IndicatorListed(
    name="Forest Area Share",
    unit="",
    required_variables={
        "Land Cover|Forest",
        "Land Cover",
    },
    equation=compute_forest_area_share,
    sdg_parameters=SdgParameters(is_indicator=True, number="15.1.1"),
)
