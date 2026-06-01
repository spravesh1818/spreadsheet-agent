.PHONY: artifacts test

FIXTURE_XLSX = spreadsheet_agent/tests/fixtures/input_1.xlsx
OUT = ./out

artifacts:
	uv run spreadsheet-engine compile $(FIXTURE_XLSX) --out $(OUT) --all-sheets

test: artifacts
	uv run pytest spreadsheet_agent/tests -q
