PYTHON := .venv/bin/python

.PHONY: setup test match package check simulate scenarios reference-setup reference-match
setup:
	uv venv --python 3.14
	uv pip install --python $(PYTHON) -r requirements.txt

test:
	PYTHONPATH=vendor/mit-starter $(PYTHON) -m unittest discover -s vendor/mit-starter -p 'test_*.py' -v
	PYTHONPATH=agent:vendor/mit-starter $(PYTHON) -m unittest discover -s tests -v

match:
	$(PYTHON) scripts/match.py --pairs 1

package:
	$(PYTHON) scripts/package.py

simulate:
	$(PYTHON) benchmarks/simulate.py --pairs 10

scenarios:
	$(PYTHON) benchmarks/scenarios.py

reference-setup:
	$(PYTHON) scripts/setup_stockfish.py
	$(PYTHON) scripts/build_native.py

reference-match:
	$(PYTHON) benchmarks/reference_match.py --pairs 5 --seconds 1

check: test match package
	$(PYTHON) scripts/check_package.py
