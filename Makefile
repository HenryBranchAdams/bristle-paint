PYTHON ?= python3
VIEWER := integrations/web-viewer
FFRAMES := integrations/fframes
NATIVE_FP_FLAGS := -O3 -fno-fast-math -ffp-contract=off

.PHONY: build-native check check-artifacts check-static check-engine check-viewer check-browser check-fframes

build-native:
	CXX="$(CXX)" $(PYTHON) -m bristle_paint build

check: check-artifacts check-engine check-browser

check-artifacts:
	$(PYTHON) scripts/check_artifacts.py

PYTHON_SOURCES := paint.py bristle_paint examples scripts tests $(VIEWER)/live
check-static:
	ruff check $(PYTHON_SOURCES)
	ty check $(PYTHON_SOURCES)

check-engine:
	$(PYTHON) -m unittest discover -s tests
	mkdir -p work
	$(CXX) -std=c++17 $(NATIVE_FP_FLAGS) tests/wet_rework.cpp -o work/wet-rework
	work/wet-rework

check-viewer:
	npm --prefix $(VIEWER) test
	npm --prefix $(VIEWER) run build
	$(PYTHON) -m unittest discover -s $(VIEWER)/live


check-browser: check-viewer
	npm --prefix $(VIEWER) run test:browser

check-fframes:
	cd $(FFRAMES) && cargo build --locked --release && cargo test --locked --release
	PATH="$$(pwd)/$(FFRAMES)/target/release:$$PATH" $(PYTHON) -m unittest discover -s tests -p test_relief_replay.py

.PHONY: setup-fframes-video
setup-fframes-video:
	git submodule update --init --depth 1 -- integrations/fframes-upstream
	cargo install --locked --version '=1.4.2' cargo-fframes

.PHONY: check-wet-edge
check-wet-edge:
	$(PYTHON) evaluation/authoring/wet_edge.py --check --output work/wet-edge/straight
	$(PYTHON) evaluation/authoring/wet_edge.py --check --curved --output work/wet-edge/curved
