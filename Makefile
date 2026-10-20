PYTHON := .venv/bin/python

.PHONY: setup test match package check
setup:
	uv venv --python 3.14
	uv pip install --python $(PYTHON) -r requirements.txt

test:
	PYTHONPATH=vendor/mit-starter $(PYTHON) -m unittest discover -s vendor/mit-starter -p 'test_*.py' -v

match:
	$(PYTHON) scripts/match.py --pairs 1

package:
	$(PYTHON) scripts/package.py

check: test match package
