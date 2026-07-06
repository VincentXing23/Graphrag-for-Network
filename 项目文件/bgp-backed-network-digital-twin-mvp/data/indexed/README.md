# indexed

This directory stores runtime GraphRAG metadata and local indexes, for example:

- `snapshot_registry.json`
- document chunk manifests
- vector cache metadata
- other temporary retrieval artifacts

The application creates and updates this directory automatically. Runtime contents are ignored by `.gitignore`; this README is kept so the directory purpose is visible in a fresh checkout.
