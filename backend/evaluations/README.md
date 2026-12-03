# Audit evaluation

`benchmark.json` is a synthetic smoke set with provisional, project-authored labels. It is **not** a human-reviewed benchmark and must not be used to claim representative score accuracy.

After setting `LLM_PROVIDER`, `LLM_MODEL`, and `LLM_API_KEY` in the local `.env`, run from the repository root:

```powershell
.\.venv\Scripts\python.exe backend\evaluations\run_evaluation.py --output backend\evaluations\results\latest.json
```

The runner reports score MAE and status agreement where reference labels permit comparison, RAG source precision/recall when expected sources are provided, deterministic compliance precision/recall, model latency, token usage, and estimated provider cost. WER remains unavailable until a human-verified reference transcript and matching audio are added. Have a QA analyst approve or correct every expected label before treating the metrics as evaluation results.
