# Fogitos

Fogitos plays Fog of War chess in MIT 6.7980. Each side sees only part of the board and wins by capturing the opposing king. Our bot tracks positions compatible with its private observations, samples boards to search, and chooses one move across those possibilities.

**Read the [project report (PDF)](output/pdf/fogitos-report.pdf)** for the progression from the random starter through arena v15. **[Download the v14 checkpoint](https://github.com/joshcliu/fog-of-war/releases/download/course-archive-2026-12/fogitos-v12-rc17.zip)** to run the version we restored on December 11. It uses RC17 for both colors. [Arena reactivation receipt](results/arena-route/submitted-v14-rc17/reactivation-20261211.json)

| To explore | Start here |
| --- | --- |
| How the bot works | [Report source](report/main.tex) and [v14 engine and launcher](submission/arena-v14/) |
| Which version produced a result | [Arena versions, downloads and hashes](releases/README.md) |
| What we tested | [Research and results guide](docs/research-status.md) and [benchmark protocols](benchmarks/plans/) |
| Later release candidates | [Arena experiments](benchmarks/arena_route/) and [release settings](benchmarks/arena_route/release/) |
| Unsubmitted candidates and design proposals | [Experimental work](experimental/README.md) |
| Training and evaluation data | [Game corpus and selection rules](data/quality-games-2026-11-23/README.md) |
| Course starter and third-party engines | [Source credits](docs/provenance.md) |

### Run locally

The Makefile runs the development harness. From the repository root, use Python 3.10+, Make and `uv`.

```sh
make setup PYTHON_VERSION=3.12
uv pip install --python .venv/bin/python -r requirements-tests.txt
make test
make reference-setup
make research-match SECONDS=0.1 WORLDS=32 MAX_PLIES=40 BASE_TIME=15 INCREMENT=0.1
```

The last command plays a short match with the development bot. To run an exact arena checkpoint on Linux, unpack its release ZIP in an empty directory and use its bundled `run.sh` with the referee. It includes the matching models and native executables. [Development and Sketch5 instructions](docs/development.md) · [Arena package format](benchmarks/arena_route/release/SUBMISSION.md)

### Inspect the experiments

Run `make repo-audit` to check sources, links and the October evidence archive. Run `make viewer` to open the [local viewer](http://127.0.0.1:7980/) after restoring the evidence you want to browse. The [research guide](docs/research-status.md) explains which files are in Git and which are downloadable.
