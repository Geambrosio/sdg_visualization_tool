import itertools

import setuptools

with open("README.md", "r") as fh:
    long_description = fh.read()

extras_require = dict(
    visu=["matplotlib>=3.2"],
    dev=["black", "ipykernel"],
    test=["pytest>=3.8", "hypothesis>=4.53"],
)

# Add all extra requirements
extras_require["all"] = list(set(itertools.chain(*extras_require.values())))

setuptools.setup(
    name="sdg_tool",
    version="0.0",
    author="",
    author_email="",
    description="A set of tools for sdg processing and visualization",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="",
    packages=setuptools.find_packages(),
    classifiers=[],
    python_requires=">=3.8",
    install_requires=[
        "numpy>=1.20",
        "scipy>=1.5",
        "pandas>=1.1",
        "openpyxl>=3.0.9",
        "xarray>=0.16",
        "dask>=2022.4",
        "Pint==0.18",
        "iam-units==2021.11.12",
        "pydantic>=2.4.0",
        "pint-xarray>=0.2.1",
        "tqdm>=4.62",
        "loguru>=0.5.3",
    ],
    extras_require=extras_require,
    tests_require=["pytest"],
    entry_points={
        "xarray.backends": [
            "reporting-tool=sdg_tool.utils.xarray_engine:ReportingToolsBackendEntrypoint"
        ],
        "console_scripts": ["sdg=sdg_tool.main:main"],
    },
)
