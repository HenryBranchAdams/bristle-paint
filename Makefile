PYTHON ?= python3
VIEWER := integrations/web-viewer
FFRAMES := integrations/fframes

.PHONY: check check-artifacts check-engine check-viewer check-browser check-fframes

check: check-artifacts check-engine check-browser

check-artifacts:
	$(PYTHON) scripts/check_artifacts.py

check-engine:
	$(PYTHON) -m unittest discover -s tests
	mkdir -p work
	$(CXX) -std=c++17 -O2 tests/wet_rework.cpp -o work/wet-rework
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
