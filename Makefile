.PHONY: run test bench serve

PYTHON ?= $(shell if [ -x .venv/bin/python ]; then echo .venv/bin/python; elif [ -x .venv/Scripts/python.exe ]; then echo .venv/Scripts/python.exe; else echo python3; fi)

run:
	PYTHONPATH=src $(PYTHON) -m pytest -q
	PYTHONPATH=src $(PYTHON) -m bond_engine demo

test:
	PYTHONPATH=src $(PYTHON) -m pytest -v

bench:
	PYTHONPATH=src $(PYTHON) -m bond_engine bench

serve:
	PYTHONPATH=src $(PYTHON) -m bond_engine serve --host 0.0.0.0 --port 8000

