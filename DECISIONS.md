# Changes from the master context
| Proposed | Built | Why |
|---|---|---|
| Django + DRF | Flask + SQLite | Django could not be installed in the build environment; fewer files |
| OR-Tools CP-SAT | Custom Python search + max-flow | OR-Tools unavailable; solves the V4 data in seconds |
| FAISS + Sentence Transformers | BM25 keyword search | no large downloads |
| NetworkX + Cytoscape.js | small built-in graph drawn in SVG | works offline |
| Django templates + HTMX | Bootstrap 5 + plain JS | single-page UI over the JSON API |
| Many Django apps | `app/`, `solver/`, `ai/` | easier to read |

Kept: no chat history, multi-college isolation, independent validator, approval-based PULSE.
