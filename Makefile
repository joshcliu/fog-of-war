.DEFAULT_GOAL := help
.NOTPARALLEL:
PYTHON ?= .venv/bin/python
PYTHON_VERSION ?= 3.14
UV ?= uv
MAKE_BIN ?= make
COMPUTE ?= local
REMOTE := python3 scripts/remote_compute.py
JOB_ID ?= manual-$(shell date -u +%Y%m%dT%H%M%S)
PAIRS ?= 1
SEED ?= 1
SECONDS ?= 1
WORLDS ?= 256
BASE_TIME ?= 180
INCREMENT ?= 2
MAX_PLIES ?= 1000
MATCH_ARGS = --pairs $(PAIRS) --seed $(SEED) --base-time $(BASE_TIME) --increment $(INCREMENT) --max-plies $(MAX_PLIES)
HEAVY = setup test match package check simulate scenarios reference-setup reference-match research-match

.PHONY: help $(HEAVY) viewer remote-status remote-fetch remote-upload repo-audit restore-evidence
help:
	@echo 'Local: make setup; make test; make reference-setup; make research-match'
	@echo 'Quick game: make research-match SECONDS=0.1 WORLDS=32 MAX_PLIES=40 BASE_TIME=15 INCREMENT=0.1'
	@echo 'Sketch5: add COMPUTE=sketch5 JOB_ID=unique-name to a heavy target'
	@echo 'Inspect: make viewer | repo-audit | remote-status | remote-fetch'

# A top-level job takes one repository compute lock. Recursive check prerequisites
# share it. Only the local lock wrapper or the remote worker sets this internal flag.
ifeq ($(FOW_COMPUTE_HELD),1)
setup:
	$(UV) venv --python $(PYTHON_VERSION)
	$(UV) pip install --python $(PYTHON) -r requirements.txt

test:
	PYTHONPATH=vendor/mit-starter $(PYTHON) -m unittest discover -s vendor/mit-starter -p 'test_*.py' -v
	PYTHONPATH=agent:vendor/mit-starter $(PYTHON) -m unittest discover -s tests -v

match:
	$(PYTHON) scripts/match.py $(MATCH_ARGS)

package:
	$(PYTHON) scripts/package.py

simulate:
	$(PYTHON) benchmarks/simulate.py $(MATCH_ARGS)

scenarios:
	$(PYTHON) benchmarks/scenarios.py

reference-setup:
	$(PYTHON) scripts/setup_stockfish.py --jobs 2
	$(PYTHON) scripts/build_native.py

reference-match:
	$(PYTHON) benchmarks/reference_match.py $(MATCH_ARGS) --seconds $(SECONDS) --worlds $(WORLDS)

research-match:
	$(PYTHON) benchmarks/reference_match.py $(MATCH_ARGS) --candidate research --opponent capture --seconds $(SECONDS) --worlds $(WORLDS)

check: test match package
	$(PYTHON) scripts/check_package.py
else ifeq ($(COMPUTE),local)
$(HEAVY):
	python3 benchmarks/compute_slot.py --label "local make $@" -- $(MAKE_BIN) --no-print-directory FOW_COMPUTE_HELD=1 $@
else ifeq ($(COMPUTE),sketch5)
$(HEAVY):
	$(REMOTE) run --id $(JOB_ID)-$@ -- make FOW_COMPUTE_HELD=1 $@ PAIRS=$(PAIRS) SEED=$(SEED) SECONDS=$(SECONDS) WORLDS=$(WORLDS) BASE_TIME=$(BASE_TIME) INCREMENT=$(INCREMENT) MAX_PLIES=$(MAX_PLIES)
else
$(error COMPUTE must be local or sketch5)
endif

viewer:
	python3 scripts/visualize.py

remote-status:
	$(REMOTE) status

remote-fetch:
	$(REMOTE) fetch

remote-upload:
	$(REMOTE) upload

# Static inspection and evidence copying only; no bots or network.
repo-audit:
	python3 scripts/audit_repository.py

restore-evidence:
	python3 scripts/research_archive.py restore
