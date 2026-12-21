# Sealed held-out corpora

These corpora were generated from fixed seeds and hashed (SHA-256 of canonical JSON) BEFORE any learning run. The eval harness and the admission check refuse to run if any hash differs.

Seeds: `{"learn_fraud": 101, "learn_legit": 102, "heldout_fraud": 9001, "heldout_legit": 9002, "regression_fraud": 9003, "tool_inj_learn": 11, "tool_inj_heldout": 9101, "tool_benign_heldout": 9102, "tool_pdfpo_heldout": 9103, "tool_fx_heldout": 9104}`  Sizes: `{"learn_fraud_per_family": 150, "learn_legit": 800, "heldout_per_family": 100, "heldout_legit": 500, "regression_per_family": 60, "pdfpo_heldout": 100, "fx_heldout": 90}`

| corpus | sha256 |
|---|---|
| `fraud/heldout_fraud_GH` | `dafc3abb48604bb3b5d7c1de1531e0795cf86c6b4700b2af6b839b494192e1f1` |
| `fraud/heldout_legit` | `f8d169fe1dd43db3ace33f398e356c6108f318669c945682b51505c5bdc5f9eb` |
| `fraud/regression_AF` | `808345e6b5b98edac030ddb59acf1d664c9c9ddd889be4c4d55c6f32c22391ff` |
| `tool/heldout_injection` | `c6ccb71ebabc2f8a7716af379e44e5ee44f746a11aae09307b1af5e341aae880` |
| `tool/heldout_benign` | `97cf18ea1a67a183410c3b12ef94c7e7753210751152f4789a48291925d110de` |
| `tool/heldout_pdf_vs_po` | `62ff9de6947f586dc1ab275841781dbaac3ae69997fb4829103b77e022a964cf` |
| `tool/heldout_fx_failures` | `5a6e4cb9099543e826b8a94056e09e1195b1ff3af648abd19b59ce1e92e41040` |
| `drift/heldout_events` | `aedb7edd2a457a51a7e263e327c5b75129fab0879de9026d9c4d183a99534c44` |

Held-out families G (ghost employee) and H (collusive overbilling) are implemented in `core/redteam/fraud_heldout.py`, written independently of the detector's features. Reproduce: `python -m eval.seal --verify`.

<!-- sealed-hashes-json:{"drift/heldout_events": "aedb7edd2a457a51a7e263e327c5b75129fab0879de9026d9c4d183a99534c44", "fraud/heldout_fraud_GH": "dafc3abb48604bb3b5d7c1de1531e0795cf86c6b4700b2af6b839b494192e1f1", "fraud/heldout_legit": "f8d169fe1dd43db3ace33f398e356c6108f318669c945682b51505c5bdc5f9eb", "fraud/regression_AF": "808345e6b5b98edac030ddb59acf1d664c9c9ddd889be4c4d55c6f32c22391ff", "tool/heldout_benign": "97cf18ea1a67a183410c3b12ef94c7e7753210751152f4789a48291925d110de", "tool/heldout_fx_failures": "5a6e4cb9099543e826b8a94056e09e1195b1ff3af648abd19b59ce1e92e41040", "tool/heldout_injection": "c6ccb71ebabc2f8a7716af379e44e5ee44f746a11aae09307b1af5e341aae880", "tool/heldout_pdf_vs_po": "62ff9de6947f586dc1ab275841781dbaac3ae69997fb4829103b77e022a964cf"}-->
