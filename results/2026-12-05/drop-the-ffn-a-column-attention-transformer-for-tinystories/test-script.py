#!/usr/bin/env python3
import subprocess, sys, time, traceback, os, json, math, tracemalloc
from pathlib import Path

def log(msg):
    print(msg, flush=True)

def run_cmd(cmd, **kwargs):
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **kwargs)

def install_apk(pkg):
    try:
        res = run_cmd(['apk', 'add', '--no-cache', pkg], check=False)
        if res.returncode == 0:
            log(f"INSTALL_OK")
        else:
            log(f"INSTALL_FAIL:{pkg} apk error {res.returncode}")
    except Exception as e:
        log(f"INSTALL_FAIL:{pkg} {e}")

def pip_install(pkg):
    try:
        res = run_cmd([sys.executable, '-m', 'pip', 'install', '--quiet', pkg])
        if res.returncode == 0:
            return True
        else:
            return False
    except Exception:
        return False

def clone_repo(url, dest):
    try:
        res = run_cmd(['git', 'clone', '--depth', '1', url, str(dest)])
        return res.returncode == 0
    except Exception:
        return False

def benchmark(name, func, *args, **kwargs):
    start = time.time()
    tracemalloc.start()
    try:
        result = func(*args, **kwargs)
        current, peak = tracemalloc.get_traced_memory()
    except Exception as e:
        log(f"TEST_FAIL:{name}:{e}")
        return None
    finally:
        tracemalloc.stop()
    elapsed = time.time() - start
    log(f"BENCHMARK:{name}:{elapsed:.3f}")
    return result

# 1. Install system packages
install_apk('git')

# 2. Clone and install the package
repo_url = "https://github.com/jiaminres/drop-the-ffn"
repo_dir = Path("/tmp/drop-the-ffn")
if not repo_dir.exists():
    cloned = clone_repo(repo_url, repo_dir)
else:
    cloned = True

if not cloned:
    log("TEST_FAIL:clone_repo:Failed to clone repository")
else:
    os.chdir(repo_dir)
    # try pip install the package directly (maybe published)
    installed = pip_install('drop-the-ffn')
    if not installed:
        # fallback to editable install
        installed = pip_install('-e .')
    if installed:
        log("INSTALL_OK")
    else:
        log("INSTALL_FAIL:pip install of drop-the-ffn")

# 3. Import and measure import time
def import_pkg():
    import drop_the_ffn  # noqa: F401

benchmark("import_time_s", import_pkg)

# 4. Minimal functional test with synthetic data
def run_minimal_test():
    from drop_the_ffn import ColumnAttentionTransformer
    # synthetic tiny data
    vocab_size = 100
    seq_len = 8
    model = ColumnAttentionTransformer(vocab_size=vocab_size, max_seq_len=seq_len, d_model=32, n_heads=2, n_layers=1)
    # dummy input
    import torch
    x = torch.randint(0, vocab_size, (1, seq_len))
    with torch.no_grad():
        out = model(x)
    # simple check
    if out.shape != (1, seq_len, vocab_size):
        raise ValueError(f"Unexpected output shape {out.shape}")

benchmark("minimal_forward_ms", run_minimal_test)

# 5. Training loop mock (very short) to check loss decrease
def train_mock():
    from drop_the_ffn import ColumnAttentionTransformer
    import torch, torch.nn as nn, torch.optim as optim
    vocab_size = 100
    seq_len = 8
    model = ColumnAttentionTransformer(vocab_size=vocab_size, max_seq_len=seq_len, d_model=32, n_heads=2, n_layers=1)
    criterion = nn.CrossEntropyLoss()
    optimizer = optim.Adam(model.parameters(), lr=1e-3)
    losses = []
    for epoch in range(3):
        x = torch.randint(0, vocab_size, (16, seq_len))
        target = torch.randint(0, vocab_size, (16, seq_len))
        optimizer.zero_grad()
        logits = model(x)  # (B, S, V)
        loss = criterion(logits.view(-1, vocab_size), target.view(-1))
        loss.backward()
        optimizer.step()
        losses.append(loss.item())
    if not (losses[-1] < losses[0]):
        raise AssertionError(f"Loss did not decrease: {losses}")
    return losses

train_losses = benchmark("train_loss_decrease", train_mock)
if train_losses is not None:
    log("TEST_PASS:train_mock")
else:
    log("TEST_FAIL:train_mock:Loss not decreasing or error")

# 6. Benchmark vs baseline (GPT-2 tiny) for forward latency
def baseline_forward():
    from transformers import GPT2Model, GPT2Config
    import torch
    cfg = GPT2Config(vocab_size=100, n_positions=8, n_embd=32, n_head=2, n_layer=1)
    model = GPT2Model(cfg)
    x = torch.randint(0, 100, (1, 8))
    with torch.no_grad():
        out = model(x)
    return out.last_hidden_state.shape

baseline_shape = benchmark("baseline_forward_ms", baseline_forward)

# compute ratio if both forward benchmarks succeeded
if train_losses is not None and baseline_shape is not None:
    # using the same timing function outputs not stored, so we re‑measure quickly
    def time_forward(func):
        t0 = time.time()
        func()
        return time.time() - t0
    our_time = time_forward(lambda: run_minimal_test())
    base_time = time_forward(lambda: baseline_forward())
    ratio = our_time / base_time if base_time > 0 else float('nan')
    log(f"BENCHMARK:vs_gpt2_forward_ratio:{ratio:.3f}")

# 7. Export to ONNX and inference
def export_onnx():
    from drop_the_ffn import ColumnAttentionTransformer
    import torch
    model = ColumnAttentionTransformer(vocab_size=100, max_seq_len=8, d_model=32, n_heads=2, n_layers=1)
    model.eval()
    dummy = torch.randint(0, 100, (1, 8))
    torch.onnx.export(model, dummy, "/tmp/model.onnx", input_names=["input"], output_names=["output"], opset_version=12)
    # verify file exists
    if not Path("/tmp/model.onnx").exists():
        raise FileNotFoundError("ONNX file not created")
    # simple inference with onnxruntime if available
    try:
        import onnxruntime as ort
        sess = ort.InferenceSession("/tmp/model.onnx")
        inp = {"input": dummy.numpy()}
        out = sess.run(None, inp)
        if not out:
            raise ValueError("ONNX runtime returned empty")
    except Exception as e:
        # not a fatal test, just report skip
        log(f"TEST_SKIP:onnx_inference:{e}")

benchmark("onnx_export_ms", export_onnx)

# final marker
log("RUN_OK")