# Contributing

Use a fresh Python 3.10+ environment. Install the package from the checkout and run the offline checks.

```sh
python -m pip install ".[dev,preview]"
python -m pytest -q
ruff check figferry tests
ruff format --check figferry tests
```

For a drawing change, include a small original input, expected object IDs and connections, and a regression test in both formats. Reopen the outputs. When testing a renderer, record the OS, software version, fonts, and any visual mismatch separately.

Keep personal paths, credentials, client profiles, unpublished data and commercial font binaries out of commits. Record the origin and license of any reused material. Report destructive changes or security concerns privately to the maintainers.

Contributions are offered under the [MIT license](LICENSE).
