PYTHON ?= python3
CONTAINERLAB ?= containerlab
DOCKER ?= docker
TOPOLOGY ?= lab/containerlab/topology.clab.yml
LAB_NAME ?= bgp-backed-network-digital-twin-mvp
R2_CONTAINER := clab-$(LAB_NAME)-r2

.PHONY: test test-pytest test-local demo explain collect-samples scale-generate scale-explain api graphrag-verify lab-up lab-down bgp-show break-link restore-link collect-live-before collect-live-after explain-live

test:
	$(PYTHON) -m pytest || $(PYTHON) -m tests.run_tests

test-pytest:
	$(PYTHON) -m pytest

test-local:
	$(PYTHON) -m tests.run_tests

demo:
	$(PYTHON) -m src.demo

explain:
	$(PYTHON) -m src.explain --before data/snapshot_before.json --after data/snapshot_after.json --src r1 --prefix 10.4.0.0/24

collect-samples:
	$(PYTHON) -c "from src.collect import collect_samples; collect_samples('samples/frr_before', 'before', 'data/snapshot_before.generated.json'); collect_samples('samples/frr_after', 'after', 'data/snapshot_after.generated.json')"

scale-generate:
	$(PYTHON) -m src.generate_scale_graph --output-dir data/scale

scale-explain:
	$(PYTHON) -m src.scale_explain --before data/scale/snapshot_before.scale.json --after data/scale/snapshot_after.scale.json --src region1-edge01 --prefix 10.4.15.0/24

api:
	$(PYTHON) -m uvicorn src.api:app --host 0.0.0.0 --port 8000

graphrag-verify:
	$(PYTHON) verify_graphrag.py

lab-up:
	$(CONTAINERLAB) deploy -t $(TOPOLOGY)

lab-down:
	$(CONTAINERLAB) destroy -t $(TOPOLOGY) --cleanup

bgp-show:
	for node in r1 r2 r3 r4; do \
	  echo "=== $$node ==="; \
	  $(DOCKER) exec clab-$(LAB_NAME)-$$node vtysh -c "show bgp ipv4 unicast summary"; \
	done

break-link:
	$(DOCKER) exec $(R2_CONTAINER) ip link set eth2 down

restore-link:
	$(DOCKER) exec $(R2_CONTAINER) ip link set eth2 up

collect-live-before:
	$(PYTHON) -m src.collect --mode live --snapshot-id before --output data/snapshot_before.live.json --lab-name $(LAB_NAME) --topology-file $(TOPOLOGY)

collect-live-after:
	$(PYTHON) -m src.collect --mode live --snapshot-id after --output data/snapshot_after.live.json --lab-name $(LAB_NAME) --topology-file $(TOPOLOGY)

explain-live:
	$(PYTHON) -m src.explain --before data/snapshot_before.live.json --after data/snapshot_after.live.json --src r1 --prefix 10.4.0.0/24
