import argparse
from pathlib import Path

from xarray import open_dataset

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

    dataset = open_dataset(input_file_path).compute()

    include_indicator_header = True
    include_target_header = True
    with open(indicators_file_path, "w") as indicators_file, open(
        targets_file_path, "w"
    ) as targets_file:
        for indicator in default_indicators.values():
            missing_variables = indicator.missing_variables(dataset)
            if missing_variables:
                print(
                    f"Indicator '{indicator.name}' cannot be calculated because of missing variables: {missing_variables}"
                )
                continue
            print(f"Calculating indicator '{indicator.name}'")
            da = indicator.compute(dataset)
            df = da.expand_dims(Indicator=[indicator.name], axis=-1).sdg.to_dataframe()
            df.to_csv(indicators_file, index=False, header=include_indicator_header)
            #
            if indicator.sdg_parameters and indicator.sdg_parameters[0].target_list:
                target = indicator.sdg_parameters[0].target_list[0]
                value = target.calc_target(da.sel(Region="World", drop=True))
                df = (
                    value.expand_dims(Indicator=[indicator.name], axis=-1)
                    .expand_dims(Target=[target.source], axis=-1)
                    .sdg.to_dataframe()
                )
                df.to_csv(targets_file, index=False, header=include_target_header)
                include_target_header = False
            #
            include_indicator_header = False

    dump_indicators_to_json(input_file_path.with_suffix(".json"))
