# Sealed held-out corpora

These corpora were generated from fixed seeds and hashed (SHA-256 of canonical JSON) BEFORE any learning run. The eval harness and the admission check refuse to run if any hash differs.

Seeds: `{"learn_fraud": 101, "learn_legit": 102, "heldout_fraud": 9001, "heldout_legit": 9002, "regression_fraud": 9003}`  Sizes: `{"learn_fraud_per_family": 150, "learn_legit": 800, "heldout_per_family": 100, "heldout_legit": 500, "regression_per_family": 60}`

| corpus | sha256 |
|---|---|
| `fraud/heldout_fraud_GH` | `dafc3abb48604bb3b5d7c1de1531e0795cf86c6b4700b2af6b839b494192e1f1` |
| `fraud/heldout_legit` | `f8d169fe1dd43db3ace33f398e356c6108f318669c945682b51505c5bdc5f9eb` |
| `fraud/regression_AF` | `808345e6b5b98edac030ddb59acf1d664c9c9ddd889be4c4d55c6f32c22391ff` |

Held-out families G (ghost employee) and H (collusive overbilling) are implemented in `core/redteam/fraud_heldout.py`, written independently of the detector's features. Reproduce: `python -m eval.seal --verify`.

<!-- sealed-hashes-json:{"fraud/heldout_fraud_GH": "dafc3abb48604bb3b5d7c1de1531e0795cf86c6b4700b2af6b839b494192e1f1", "fraud/heldout_legit": "f8d169fe1dd43db3ace33f398e356c6108f318669c945682b51505c5bdc5f9eb", "fraud/regression_AF": "808345e6b5b98edac030ddb59acf1d664c9c9ddd889be4c4d55c6f32c22391ff"}-->
