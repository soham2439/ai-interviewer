# Technical question generation with QLoRA

Use this directory from the repository root. It trains a rank-8 adapter for [Qwen2.5-0.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/tree/7ae557604adf67be50417f59c2c2f167def9a775) using PEFT, PyTorch and bitsandbytes. The model sees an assistant completion after a system message and a user prompt. Training masks the prompt so the loss rewards only the assistant turn.

## Data and evaluation

[`task.py`](task.py) reads only technical cards from the local catalog and rephrases ambiguous prompts as direct questions. The 74 training records include level, rubric and up to two earlier technical questions. The ten held-out records cover Overfitting, FastAPI, Docker and TCP. Their prompts and question histories stay outside training. The training process never reads resumes, recordings, candidate answers or saved sessions.

Evaluation counts distinct generations, single questions, candidates passing the generation filter and exact matches to a sample question. Many valid questions have different wording. Inspect the individual predictions for grounding, originality and difficulty. The interview graph applies additional topic and length checks before showing a generated prompt.

These small holdouts are checks for regressions. Evaluate with a larger, independently labeled set before relying on the results outside the demo.

## Reproduce the run

The [bundled adapter](adapter/) contains the learned rank-8 projections for this task. The original [Qwen base](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/tree/7ae557604adf67be50417f59c2c2f167def9a775) is downloaded separately. Its [license and attribution](adapter/LICENSE) accompany the adapter. This project froze the base and trained the additional projections on the examples described above.

To use these weights, install the training dependencies and skip the training command. The evaluator and development server use a new run in `artifacts/adapter` when present and otherwise use `training/adapter`. Pass `--adapter training/adapter` to select the bundled run explicitly.

Use Python 3.12 and an NVIDIA driver compatible with CUDA 12.8. Create an isolated training environment to keep GPU packages separate from the web app. The first load downloads around 1 GB of model files. A local copy of the same snapshot can be selected with `--base PATH` on each command.

```powershell
python -m venv .venv-train
.\.venv-train\Scripts\Activate.ps1
python -m pip install torch==2.8.0 --index-url https://download.pytorch.org/whl/cu128
python -m pip install -r training/requirements.txt
python -m unittest training.test_data
python -m training.train
python -m training.evaluate --compare --check-service
```

On Linux use `source .venv-train/bin/activate` for activation. For a short installation check, run `python -m training.train --limit 4 --epochs 1 --output artifacts/smoke`. The default training run writes the adapter and `run.json` to `artifacts/adapter`. Use a fresh `--output` directory for another run and pass that directory as `--adapter` to the evaluator and server. The evaluator saves full predictions under `artifacts/`. Use `--cpu` with evaluation or serving when CUDA is unavailable. CPU inference loads the base in float32, so results can differ from 4-bit inference.

Training uses [NF4 plus double quantization](https://huggingface.co/docs/peft/main/en/developer_guides/quantization), FP16 compute, frozen base weights, and LoRA projections on Q, K, V and attention output. Defaults are two epochs, one example per microbatch, two microbatches per update, gradient clipping at 1.0 and cosine decay from 0.0002. The run record includes a data fingerprint, update count, loss by epoch, elapsed time and peak allocated CUDA memory. `--checkpointing` reduces activation memory at the cost of extra compute.

## Run locally on Windows or Linux

Start the loopback-only development server from the training environment.

```powershell
python -m training.serve
```

In a separate shell for the web app, enable the trained model **before starting the application**.

```powershell
$env:QUESTION_MODEL_URL = "http://127.0.0.1:8002/v1"
```

The development server implements the non-streaming chat requests used here with greedy decoding and one inference at a time. It accepts extra request fields but has no constrained JSON decoder. Missing or rejected generations fall back to the catalog. Omit the environment variable to keep the model disabled. The default adapter name is `interview-questions`.

With either server running, run `python -m training.probe` from the second shell. It uses a held-out prompt, prints the raw prediction and exits unsuccessfully if the result fails the fixture check.

## Serve with vLLM on Linux

Use a separate [vLLM-compatible GPU environment](https://docs.vllm.ai/en/stable/getting_started/installation/gpu/) with the trained adapter directory available. Stop the development server before reusing its port.

```bash
vllm serve Qwen/Qwen2.5-0.5B-Instruct \
  --revision 7ae557604adf67be50417f59c2c2f167def9a775 \
  --host 127.0.0.1 --port 8002 --dtype half --max-model-len 4096 \
  --enable-lora --max-lora-rank 8 --lora-modules "interview-questions=$PWD/training/adapter"
```

[vLLM loads the adapter by name](https://docs.vllm.ai/en/stable/features/lora/) on the half-precision base and manages the attention KV cache with paged blocks. The URL and model name above stay the same. Check `curl http://127.0.0.1:8002/v1/models` for the adapter before starting the web app. The vLLM deployment and the Transformers development server use different inference engines and numerical precision.
