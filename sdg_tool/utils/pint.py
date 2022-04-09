from pathlib import Path

from pint import set_application_registry

# makes any calculation aware of their units. used for testing the code. (e.i. (Joules/sec) = Watts)
# When we add a new indicator we also add its units. Any calculation afterwards can be used to test units.
# speed must be distace by time. pint can also test it.
import iam_units

map_unit_names = {  # we needed new characters, like % was interpreted as something else
    "%": "percent",
    "US$": "USD_",
    "CO2-equiv": "CO2e",
}


def _mapping_unit_names(text):
    for key, value in map_unit_names.items():
        text = text.replace(key, value)
    return text


registry = (
    iam_units.registry
)  # pint requires units to be registered to an object. We are taking all IAM units to the sdg_tool
registry.load_definitions(str(Path(__file__).parent / "units.txt"))  # add our own units
registry.preprocessors.append(
    _mapping_unit_names
)  # e.i. make sure that every time it will transform % to percent

set_application_registry(registry)  # to work with xarray-pint
