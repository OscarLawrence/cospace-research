.PHONY: test validate check check-uv test-python validate-python backlog
UV ?= uv
UV_FLAGS ?=
PYTHON ?= python3
test:
	$(UV) run $(UV_FLAGS) --locked -- python -m unittest discover -s tests -v
validate:
	$(UV) run $(UV_FLAGS) --locked -- python -m kos validate
check-uv: test validate
test-python:
	$(PYTHON) -m unittest discover -s tests -v
validate-python:
	$(PYTHON) -m kos validate
check: test-python validate-python
backlog:
	$(UV) run $(UV_FLAGS) --locked -- python -m kos backlog
