from pathlib import Path

import pint
import iam_units

map_unit_names = {
    "%": "percent",
    "US$": "USD_",
    "CO2-equiv": 'CO2e',
}

def _mapping_unit_names(text):
    for key, value in map_unit_names.items():
        text = text.replace(key, value)
    return text

registry = iam_units.registry
registry.load_definitions(str(Path(__file__).parent / "units.txt"))
registry.preprocessors.append(_mapping_unit_names)

pint.set_application_registry(registry)
