# Fornecer o caminho de um arquivo do excel que contém os dados.
# Reportar os indicadores que não podem ser calculados desses dados, e porque
# Calcular todos que puder e exportar os resultados para um arquivo (CSV?)
# Exportar os metadados dos indicadores (JSON)


import argparse
from pathlib import Path

import xarray as xr

import sdg_tool as sdg
from sdg_tool.indicators import default_indicators, dump_indicators_to_json


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("file_path", help="Path to the input file")
    args = parser.parse_args()

    input_file_path = Path(args.file_path)
    indicators_file_path = input_file_path.with_suffix(".indicators.csv")
    targets_file_path = input_file_path.with_suffix(".targets.csv")
    print(f"Input file: {input_file_path}")
    print(f"Output file: {indicators_file_path}")

    dataset = sdg.SdgData(
        data=xr.open_dataset(input_file_path).compute(), indicators=default_indicators
    )
    include_indicator_header = True
    include_target_header = True
    with open(indicators_file_path, "w") as indicators_file, open(
        targets_file_path, "w"
    ) as targets_file:
        for indicator in dataset.indicators.values():
            missing_variables = indicator.missing_variables(dataset)
            if missing_variables:
                print(
                    f"Indicator '{indicator.name}' cannot be calculated because of missing variables: {missing_variables}"
                )
                continue
            print(f"Calculating indicator '{indicator.name}'")
            da = indicator.compute(dataset)
            df = (
                da.expand_dims(Indicator=[indicator.name], axis=-1)
                .to_dataset(dim="Time")
                .to_dataframe()
                .reset_index()
            )
            df.insert(loc=4, column="Unit", value=da.attrs["unit"])
            df.to_csv(indicators_file, index=False, header=include_indicator_header)
            #
            if indicator.sdg_parameters and indicator.sdg_parameters[0].target_list:
                target = indicator.sdg_parameters[0].target_list[0]
                value = target.calc_target(da.sel(Region="World"))
                df = (
                    value.expand_dims(Indicator=[indicator.name], axis=-1)
                    .expand_dims(Source=[target.source], axis=-1)
                    .to_dataset(dim="Time")
                    .to_dataframe()
                    .reset_index()
                )
                df.insert(loc=5, column="Unit", value=da.attrs["unit"])
                df.to_csv(targets_file, index=False, header=include_target_header)
                include_target_header = False
            #
            include_indicator_header = False

    dump_indicators_to_json(input_file_path.with_suffix(".json"))
