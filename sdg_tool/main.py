from pathlib import Path

from traitlets import Dict, List, TraitType, Unicode
from traitlets.config.application import Application
from xarray import open_mfdataset

from sdg_tool._version import __version__
from sdg_tool.indicators import default_indicators, dump_indicators_to_json

LINETERMINATOR = "\n"
ENCODER = "utf-8"


class TraitPath(TraitType):
    def __init__(self, *args, is_file=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.is_file = is_file

    def validate(self, obj, value) -> Path:
        if not isinstance(value, Path):
            self.error(obj, value, info="must be a Path")
        if self.is_file and not value.exists():
            self.error(obj, value, info="existent file")
        return value

    def from_string(self, s: str) -> Path:
        return Path(s)


class App(Application):
    name = "sdg_tool"
    description = "A tool to calculate SDG indicators"
    version = __version__

    input_files = List(TraitPath(is_file=True), help="List of input files (.xlsx)", config=True)
    output_file_prefix = TraitPath(
        Path("sdg_result"),
        help="Prefix for the output files (.indicators.csv, .targets.csv)",
        config=True,
    )
    project_name = Unicode("SDG Project", help="Name of the project", config=True)

    aliases = Dict(  # type:ignore[assignment]
        {
            "i": "App.input_files",
            "o": "App.output_file_prefix",
            "p": "App.project_name",
        }
    )

    def start(self) -> None:
        if not self.input_files:
            self.log.error("No input files provided")
            return

        self.log.info(f"Input files: {self.input_files}")
        self.log.info(f"Output file prefix: {self.output_file_prefix}")

        indicators_file_path = self.output_file_prefix.with_suffix(".indicators.csv")
        targets_file_path = self.output_file_prefix.with_suffix(".targets.csv")

        dataset = open_mfdataset(self.input_files, engine="reporting-tool").compute()

        include_indicator_header = True
        include_target_header = True
        with (
            open(indicators_file_path, mode="w", newline=LINETERMINATOR, encoding=ENCODER) as indicators_file,
            open(targets_file_path, mode="w", newline=LINETERMINATOR, encoding=ENCODER) as targets_file,
        ):
            for indicator in default_indicators.values():
                missing_variables = indicator.missing_variables(dataset)
                if missing_variables:
                    self.log.warning(
                        f"Indicator '{indicator.name}' cannot be calculated because of missing variables: {missing_variables}"
                    )
                    continue
                self.log.info(f"Calculating indicator '{indicator.name}'")
                da = indicator.compute(dataset)
                df = (
                    da.expand_dims(Project=[self.project_name], axis=0)
                    .expand_dims(Indicator=[indicator.name], axis=-1)
                    .expand_dims(Definition=[indicator.definition], axis=-1)
                    .sdg.to_dataframe()
                )
                df.to_csv(
                    indicators_file,
                    index=False,
                    header=include_indicator_header,
                    lineterminator=LINETERMINATOR,
                    encoding=ENCODER,
                )
                #
                iter_targets = (t for p in indicator.sdg_parameters for t in p.target_list)
                for target in iter_targets:
                    self.log.debug(f"Calculating {target=}")
                    value = target.calc_target(da.sel(Region="World", drop=True))
                    value.attrs["unit"] = indicator.unit
                    main_target_for_sdg = (
                        target.main_target_for_sdg if target.main_target_for_sdg is not None else ""  # type:ignore[attr-defined]
                    )
                    boundary_description = (
                        target.boundary_description if target.boundary_description is not None else ""  # type:ignore[attr-defined]
                    )
                    df = (
                        value.expand_dims(Project=[self.project_name], axis=0)
                        .expand_dims(Indicator=[indicator.name], axis=-1)
                        .expand_dims(Reference=[target.source], axis=-1)  # type:ignore[attr-defined]
                        .expand_dims(main_target_for_sdg=[main_target_for_sdg], axis=-1)
                        .expand_dims(boundary_description=[boundary_description], axis=-1)
                        .sdg.to_dataframe()
                    )
                    df.to_csv(
                        targets_file,
                        index=False,
                        header=include_target_header,
                        lineterminator=LINETERMINATOR,
                        encoding=ENCODER,
                    )
                    include_target_header = False
                #
                include_indicator_header = False

        dump_indicators_to_json(self.output_file_prefix.with_suffix(".json"))


def main():
    app = App()
    app.initialize()
    app.start()
