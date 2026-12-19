# %% [markdown]
# # PortReady: base vs adapted evaluation (Kaggle GPU notebook)
# Runs the held-out PortReady test set through **Qwen/Qwen3.5-4B (base)** and **PortReady (LoRA adapter)**
# with identical prompts and greedy decoding, then scores both with `eval/score.py`.
# Settings: Accelerator = GPU (T4 x2 or P100), Internet = On.

# %%
!pip install -q -U "transformers>=4.57" peft accelerate huggingface_hub

# %%
import json, sys, time, torch
from pathlib import Path
from huggingface_hub import snapshot_download
from transformers import AutoModelForImageTextToText, AutoTokenizer

BASE_ID = "Qwen/Qwen3.5-4B"
ADAPTER_REPO = "Ashfaque94/PortReady-Qwen3.5-4B"  # the released LoRA repo on Hugging Face
work = Path("/kaggle/working/portready"); work.mkdir(parents=True, exist_ok=True)
# Use an attached Kaggle dataset / model copy of the release folder if present, else download from Hugging Face
import shutil
inp = Path("/kaggle/input")
cfg = list(inp.rglob("adapter_config.json")) if inp.exists() else []
if cfg:
    search_root = inp
    ADAPTER = str(cfg[0].parent)
    print("using attached Kaggle copy:", ADAPTER)
else:
    search_root = Path(snapshot_download(ADAPTER_REPO, local_dir=str(work / "release")))
    ADAPTER = str(search_root)
adapter_file = str(Path(ADAPTER) / "adapter_model.safetensors")
# rebuild the small repo layout (tools/, eval/, data/) in /kaggle/working, whatever the upload layout was
for rel in ["tools/portready_schema.py", "eval/score.py", "eval/testset_v1.jsonl", "data/paris-mou-deficiency-codes-2024-07.txt"]:
    src = next(search_root.rglob(Path(rel).name))
    (work / rel).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(src, work / rel)
SRC = work
sys.path.insert(0, str(SRC / "tools"))
from portready_schema import build_prompt  # noqa: E402

test = [json.loads(l) for l in (SRC / "eval/testset_v1.jsonl").read_text().splitlines() if l.strip()]
print(len(test), "test findings")

# %%
dtype = torch.bfloat16 if torch.cuda.is_available() and torch.cuda.is_bf16_supported() else torch.float16
tok = AutoTokenizer.from_pretrained(BASE_ID)
# Qwen3.5 checkpoints are Qwen3_5ForConditionalGeneration; the LoRA targets model.language_model.*,
# so load the same class (AutoModelForCausalLM would load a text-only class and silently skip the adapter).
model = AutoModelForImageTextToText.from_pretrained(BASE_ID, torch_dtype=dtype, device_map="auto")
model.eval()

tok.padding_side = "left"
if tok.pad_token is None:
    tok.pad_token = tok.eos_token

def chat_text(text):
    msgs = [{"role": "user", "content": build_prompt(text)}]
    try:
        return tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False)
    except TypeError:
        return tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)

def chat_input(text):
    return tok(chat_text(text), return_tensors="pt").to(model.device)

@torch.no_grad()
def run(m, name, max_new_tokens=900, batch=8):
    out_path = work / f"preds_{name}.jsonl"
    t0, n_tok = time.time(), 0
    with out_path.open("w") as f:
        for i in range(0, len(test), batch):
            chunk = test[i:i + batch]
            x = tok([chat_text(t["prompt"]) for t in chunk], return_tensors="pt", padding=True).to(model.device)
            y = m.generate(**x, max_new_tokens=max_new_tokens, do_sample=False, pad_token_id=tok.pad_token_id)
            for t, row in zip(chunk, y[:, x["input_ids"].shape[1]:]):
                n_tok += int((row != tok.pad_token_id).sum())
                f.write(json.dumps({"id": t["id"], "output": tok.decode(row, skip_special_tokens=True)}) + "\n")
            print(name, i + len(chunk), "/", len(test), f"{n_tok / (time.time() - t0):.1f} tok/s")
    print(name, "done", out_path)
    return out_path

base_preds = run(model, "base")

# %%
from peft import PeftModel
adapted = PeftModel.from_pretrained(model, ADAPTER)
adapted.eval()
# fail loudly if the trained weights did not attach (e.g. module-name mismatch)
from safetensors import safe_open
ref = safe_open(adapter_file, "pt")
k = next(k for k in ref.keys() if "lora_B" in k)
live = dict(adapted.named_parameters())
name = next(n for n in live if n.endswith(k.replace("base_model.model.", "", 1).replace(".weight", ".default.weight")))
assert torch.allclose(live[name].float().cpu(), ref.get_tensor(k).float(), atol=1e-3), "adapter weights not loaded"
print("adapter loaded OK:", name)
adapted_preds = run(adapted, "portready")

# %%
import subprocess
print(subprocess.run([sys.executable, '-I', str(SRC / 'eval/score.py'), str(SRC / 'eval/testset_v1.jsonl'), str(base_preds), str(adapted_preds)], capture_output=True, text=True).stdout)

# %% [markdown]
# ## Try your own finding

# %%
finding = "Ship: bulk carrier | Next port: Rotterdam | Finding: emergency fire pump started but no water at hydrant no.5, pressure gauge zero"
x = chat_input(finding)
print(tok.decode(adapted.generate(**x, max_new_tokens=900, do_sample=False)[0, x["input_ids"].shape[1]:], skip_special_tokens=True))
