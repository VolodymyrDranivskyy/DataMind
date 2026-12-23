# Adding Your Own Occupation to DataMind

DataMind is designed so any student can reproduce the AI Exposure analysis for
**their own field** with minimal edits.

## 1. Find your occupation's SOC code

1. Open https://www.onetonline.org/
2. Search for your occupation (e.g., "Civil Engineer").
3. Open its summary page — the SOC code is at the top (e.g., `17-2051.00`).
4. Use the 6-character prefix (`17-2051`) without `.00`.

## 2. Quick path — add to an existing benchmark

Add your SOC code to `PEER_SOC_CODES` (in `ingestion/parse_onet_peers.py` or
`ingestion/parse_onet_engineering.py`):

```python
"17-2051": "Civil Engineers",