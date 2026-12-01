.PHONY: test validate check backlog
PYTHON ?= python3
test:
	$(PYTHON) -m unittest discover -s tests -v
validate:
	$(PYTHON) -m kos validate
check: test validate
backlog:
	$(PYTHON) -m kos backlog
