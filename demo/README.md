# OrderPatch distributor demo

Eight shop messages cover Hinglish, Kannada, pack sizes and a draft correction.
Compare each guarded decision with the expected one. Only applied drafts get files under `demo/out/`.
Tally/ONDC/GST previews are built from the published format, not tested live. CSV is included.

Run from the project root or unpacked model directory with Python 3.11 or newer.

```sh
python -X utf8 -m orderpatch demo --replay demo/recorded.jsonl
python -X utf8 -m orderpatch demo --replay demo/fixture.jsonl
```

Both commands work offline. The first replays final merge 7+10 replies (byte-identical to merge 7+9) captured with
vLLM. All eight decisions matched. Both clarification questions came out in
Kannada for Hinglish messages. The [transcript](TRANSCRIPT.txt) preserves
those replies. Replay now displays English templates for both questions.
The second command uses hand-written test fixtures.

For live inference, `python -m orderpatch demo` expects llama-server at
`http://127.0.0.1:8080/v1`. For Ollama or vLLM set `--base-url` and `--model`.
