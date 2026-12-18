# Offline tests and coverage

From the repository root, run the following commands with uv and Python 3.14 or newer.

```sh
uv run --locked coverage run -m pytest -q --durations=5
uv run --locked coverage html
uv run --locked coverage report --skip-covered
```

Open `htmlcov/index.html` for line and branch details. The report measures
`src/agent_state_mapper` and fails below 95% combined coverage. Running pytest
alone does not check this threshold.

The suite uses temporary files and simulated database and HTTP responses.
The large CSV test checks counts and line references across 10,002 rows.
Use the duration output to compare runs on the same machine. The test has no
fixed time limit.
