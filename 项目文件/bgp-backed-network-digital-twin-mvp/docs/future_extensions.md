# Future Extensions

The MVP already includes a FastAPI service, static UI, Neo4j/Qdrant integration, GraphRAG retrieval, sample/live/scale scenarios, and snapshot v2. Future work should extend those foundations without blurring the boundary between deterministic graph reasoning and LLM explanation.

## Data Sources

- NetBox source-of-truth inventory import.
- BGP-LS or BMP topology and control-plane ingestion.
- gNMI/OpenConfig telemetry ingestion.
- Vendor-specific collectors beyond the FRR/containerlab lab.
- Incident, log, and change-ticket ingestion for richer GraphRAG evidence.

## Analysis

- Batfish configuration validation and what-if analysis.
- SR-TE and PCEP policy modeling.
- Multi-prefix blast-radius ranking and dependency scoring.
- Historical trend analysis over registered snapshots.
- Route-policy explanation from parsed configs, not only observed route attributes.

## Productization

- Authentication and authorization for the API.
- Persistent user sessions and saved investigations.
- CI workflow for tests, linting, and generated sample validation.
- Packaged release artifacts or a published container image.
- Public license and contribution guidelines.
