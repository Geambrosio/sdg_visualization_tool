import matplotlib.pyplot as plt
import pandas as pd
import xarray as xr


class Data:
    """
    Read the data from one reporting tool file as xarray
    """

    def __init__(self, file_name):
        self.file_name = file_name
        self._excel_to_xarray()

    def _excel_to_xarray(self):
        df = pd.read_excel(self.file_name, sheet_name="data")

        ds = (
            df.pivot_table(index="Model Scenario Region Variable".split())
            .to_xarray()
            .to_array("Time")
            .to_dataset("Variable")
        )

        for var in ds.variables:
            if var in ds.coords:
                continue

            unit = df["Unit"][
                df["Variable"] == var
            ].unique()  #  for later: check Pint library to deal with units and use as test for the .py file

            if len(unit) == 1:
                ds[var].attrs["units"] = unit[
                    0
                ]  # object unit is expected to be a list of one element, so I select the first item in the list

            else:
                raise ValueError(f"There is more than one unit for the variable {var}.")

        ds = ds.assign_coords(Time=ds.Time.astype(int))

        self.ds = ds

class MultiData:  # Can I merge this class to the previous one?  (suggested name: RTtoDataset)
    """
    Use the class Data to read and compile multiple reporting tool files into one xarray Dataset
    """

    def __init__(self, file_names):
        self.file_names = file_names
        self._excel_to_xarray()

    def _excel_to_xarray(self):
        self.ds = xr.merge((Data(file_name=file).ds for file in self.file_names))
