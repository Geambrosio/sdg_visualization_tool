# Fornecer o caminho de um arquivo do excel que contém os dados.
# Reportar os indicadores que não podem ser calculados desses dados, e porque
# Calcular todos que puder e exportar os resultados para um arquivo (CSV?)
# Exportar os metadados dos indicadores (JSON)


import argparse


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("file_path", help="Path to the input file")
    args = parser.parse_args()
    file_path = args.file_path

    import sdg_tool as sdg
    import xarray as xr
    from sdg_tool.indicators import default_indicators

    dataset = sdg.SdgData(
        data=xr.open_dataset(file_path).compute(), indicators=default_indicators
    )
    dataset.report_missing()
