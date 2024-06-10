# SDG Visualization Tool

## How to contribute

- Clone the repository:

  git clone <https://github.com/Geambrosio/sdg_visualization_tool>

- Get into the folder:

  cd sdg_visualization_tool

### Dependencies

1. This project is designed to work with Python 3.8 and later versions.

1. The project uses [Hatch](https://hatch.pypa.io) as a build system and package manager. Refer to the [Hatch install](https://hatch.pypa.io/1.12/install/) to check how to install it on your system.

   - Hatch specific configuration covering the development dependencies, environments, and maintenance scripts are defined on the file [pyproject.toml](pyproject.toml). You can refer to [Environment configuration](https://hatch.pypa.io/latest/config/environment/) for more details.

   - You can check them anytime by running:

   ```plain
   % hatch env show --ascii
                                           Standalone

   +---------+---------+----------------+----------------------+------------------------------+
   | Name    | Type    | Dependencies   | Scripts              | Description                  |
   +=========+=========+================+======================+==============================+
   | default | virtual | coverage[toml] | check                | Base development environment |
   |         |         | pre-commit     | format               |                              |
   |         |         | pytest         | lint                 |                              |
   |         |         | pytest-cov     | pre-commit-install   |                              |
   |         |         |                | pre-commit-uninstall |                              |
   |         |         |                | qa                   |                              |
   |         |         |                | test                 |                              |
   |         |         |                | test-no-cov          |                              |
   |         |         |                | type                 |                              |
   +---------+---------+----------------+----------------------+------------------------------+
                                                   Matrices
   +------+---------+-------------+----------------------+----------------------+---------------------------+
   | Name | Type    | Envs        | Dependencies         | Scripts              | Description               |
   +======+=========+=============+======================+======================+===========================+
   | test | virtual | test.py3.8  | coverage[toml]       | check                | Extended test environment |
   |      |         | test.py3.9  | pre-commit           | extended             |                           |
   |      |         | test.py3.10 | pytest               | format               |                           |
   |      |         | test.py3.11 | pytest-cov           | lint                 |                           |
   |      |         | test.py3.12 | pytest-randomly      | pre-commit-install   |                           |
   |      |         |             | pytest-rerunfailures | pre-commit-uninstall |                           |
   |      |         |             | pytest-xdist         | qa                   |                           |
   |      |         |             |                      | test                 |                           |
   |      |         |             |                      | test-no-cov          |                           |
   |      |         |             |                      | type                 |                           |
   +------+---------+-------------+----------------------+----------------------+---------------------------+
   ```

### Enforcing Code Quality

1. [pre-commit](https://pre-commit.com) tool is used to enforce code quality standards.
   Even though it performs checks on the changes for every commit when installed (`hatch run pre-commit-install`),
   it is a good practice to run the checks on the whole codebase occasionally (when a new hook is added or on Pull
   Requests). You can do so by running `hatch run check <hook-id>`, for instance `hatch run check nbstripout`.
   Some of them are available as scripts as a syntax sugar, like `hatch run lint`,
   `hatch run format`, or `hatch run type`. They check the whole codebase using ruff, ruff-format, and mypy, respectively.

   - The file [project.toml](pyproject.toml) includes configuration for some of the tools, so they can be consumed from your IDE as well.
   - The file [.pre-commit-config.yaml](.pre-commit-config.yaml) includes the configuration for the pre-commit hooks.

1. The [pytest](https://docs.pytest.org/en/7.4.x/) test suite can be run from the default environment with `hatch run test`
   or `hatch run test-no-cov` (the latter without coverage check).

   Code examples on docstrings and documentation are tested by the `doctest` module (configured on the file [pyproject.toml](pyproject.toml)).
   It is integrated with pytest, so the previous test commands will also run the doctests.

1. To run all the quality checks, you can use the command `hatch run qa`.

1. To step up in the game, an extended test environment and the command `hatch run test:extended` are available to
   verify the package on different Python versions and under different conditions thanks to the pytest plugins:

   - `pytest-randomly` that randomizes the test order;
   - `pytest-rerunfailures` that re-runs tests to eliminate intermittent failures;
   - `pytest-xdist` that parallelizes the test suite and reduce runtime, to help the previous points that increase the workload;
   - The file [pyproject.toml](pyproject.toml) includes configuration for them.

#### Continuous Integration

- The workflow [ci.yaml](.github/workflows/ci.yaml) performs the verifications on every push and pull request, and deploys the package if running from a valid tag.
- The workflow [update-pre-commits.yaml](.github/workflows/update-pre-commits.yaml) is scheduled to run weekly to ensure the pre-commit hooks are up-to-date.
- Dependabot is enabled to keep the dependencies up-to-date ([dependabot.yml](.github/dependabot.yml)).

### Managing the Changelog

The project relies on [Automatically generated release notes](https://docs.github.com/en/repositories/releasing-projects-on-github/automatically-generated-release-notes) from GitHub to handle the changelog.
Refer to [Managing labels](https://docs.github.com/en/issues/using-labels-and-milestones-to-track-work/managing-labels) and add the labels from [release.yml](.github/release.yml) to automatically organize your entries. This is a nice fit for [Managing releases in a repository](https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository).

### Publishing

The action [ci.yaml](.github/workflows/ci.yaml) is triggered to publish the package to PyPi when any valid tag is pushed to the repository. The tag matching pattern is set to `v*.*.*`, for instance, `1.2.3`, `0.0.1rc2`, `2023.2.0`, etc. Notice all previous steps on CI are executed before the deployment, including static analysis and tests.

- Refer to [Adding a trusted publisher to an existing PyPI project](https://docs.pypi.org/trusted-publishers/adding-a-publisher/) to integrate the package with the PyPI project.

The process can also be triggered when a Release creates a new tag on your repo, so it synergies with the GitHub release notes cited above on the Changelog management.
