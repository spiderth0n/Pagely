.PHONY: help install test lint run demo clean

PY ?= python3
VENV := .venv
BIN := $(VENV)/bin

help:
	@echo "make install  - create .venv and install Pagely with dev extras"
	@echo "make test     - run pytest"
	@echo "make lint     - run ruff"
	@echo "make run      - preview the sample site at http://127.0.0.1:8000"
	@echo "make demo     - build the sample site into site/dist and run the MCP handshake"
	@echo "make clean    - remove build output"

install:
	$(PY) -m venv $(VENV)
	$(BIN)/pip install -e ".[dev]"

test:
	$(BIN)/pytest -q

lint:
	$(BIN)/ruff check .

run:
	$(BIN)/pagely serve --site site

demo:
	$(BIN)/pagely build --site site
	@printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' | $(BIN)/pagely mcp --site site | $(BIN)/python -c "import sys,json; [print(l[:110]) for l in sys.stdin]"
	@ls site/dist

clean:
	rm -rf site/dist site/.pagely-preview dist
