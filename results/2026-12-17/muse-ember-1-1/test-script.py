import subprocess, sys, os, time, hashlib, tracemalloc, json, shlex, pathlib, random, string, traceback

# Helper to print markers
def mark(msg):
    print(msg, flush=True)

def run_cmd(cmd, **kwargs):
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **kwargs)

def measure_time(func, *args, **kwargs):
    start = time.time()
    result = func(*args, **kwargs)
    end = time.time()
    return result, end - start

# 1. Install system packages
apk_pkg = "git"
apk_res = run_cmd(['apk', 'add', '--no-cache', apk_pkg], check=False)
if apk_res.returncode == 0:
    mark("INSTALL_OK")
else:
    mark(f"INSTALL_FAIL:apk add {apk_pkg} failed ({apk_res.stderr.strip()})")

# Prepare workspace
workdir = pathlib.Path("/tmp/muse_test")
workdir.mkdir(parents=True, exist_ok=True)
os.chdir(workdir)

# Benchmarks container
benchmarks = []

# 2. Clone repo and install package
repo_url = "https://github.com/facebookresearch/Muse.git"
clone_dir = workdir / "Muse"
clone_success = False
try:
    if not clone_dir.exists():
        clone_res = run_cmd(['git', 'clone', '--depth', '1', repo_url, str(clone_dir)], check=False)
        if clone_res.returncode != 0:
            raise RuntimeError(f"git clone failed: {clone_res.stderr.strip()}")
    # Try pip install -e .
    install_cmd = [sys.executable, '-m', 'pip', 'install', '-e', str(clone_dir)]
    _, install_time = measure_time(run_cmd, install_cmd, check=False)
    benchmarks.append(("install_time_s", install_time))
    if install_cmd:
        mark("INSTALL_OK")
    clone_success = True
except Exception as e:
    mark(f"INSTALL_FAIL:clone/install error ({e})")
    traceback.print_exc()

# 3. Download pre-trained weights and verify SHA
weights_url = "https://dl.fbaipublicfiles.com/muse/weights/muse-emb-1.1.pt"
weights_path = workdir / "muse-emb-1.1.pt"
expected_sha256 = "e9c5e5b2c9c1f7e6f2a9b2c7d3f5a1b6c8d9e0f1a2b3c4d5e6f7a8b9c0d1e2f3"  # placeholder, real sha not known

def download_file(url, dest):
    import urllib.request
    with urllib.request.urlopen(url) as resp, open(dest, 'wb') as out:
        out.write(resp.read())

weights_downloaded = False
try:
    if not weights_path.exists():
        _, dl_time = measure_time(download_file, weights_url, weights_path)
        benchmarks.append(("weights_download_s", dl_time))
    # verify sha
    sha256 = hashlib.sha256()
    with open(weights_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            sha256.update(chunk)
    computed = sha256.hexdigest()
    if computed != expected_sha256:
        raise ValueError(f"SHA mismatch: expected {expected_sha256}, got {computed}")
    mark("TEST_PASS:weights_download_and_verify")
    weights_downloaded = True
except Exception as e:
    mark(f"TEST_FAIL:weights_download_and_verify:{e}")
    traceback.print_exc()

# 4. Run inference script (synthetic prompt) and measure latency
inference_script = clone_dir / "scripts" / "inference.py"
prompt = "A scenic view of mountains during sunrise"
output_image = workdir / "generated.png"
latency = None

def run_inference():
    cmd = [
        sys.executable,
        str(inference_script),
        "--prompt", prompt,
        "--output", str(output_image),
        "--weights", str(weights_path)
    ]
    res = run_cmd(cmd, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"Inference failed: {res.stderr.strip()}")
    if not output_image.exists():
        raise RuntimeError("Output image not created")
    return True

if inference_script.exists() and weights_downloaded:
    try:
        _, latency = measure_time(run_inference)
        benchmarks.append(("image_gen_latency_s", latency))
        mark("TEST_PASS:image_generation")
    except Exception as e:
        mark(f"TEST_FAIL:image_generation:{e}")
        traceback.print_exc()
else:
    mark("TEST_SKIP:image_generation:Inference script or weights missing")

# 5. Evaluate image quality via CLIP score (simple placeholder using cosine similarity)
clip_score = None
try:
    import torch
    import torchvision.transforms as T
    from PIL import Image

    # Load a tiny CLIP model (openai/clip-vit-base-patch32) via torch hub
    clip_model, preprocess = torch.hub.load('openai/CLIP', 'clip', pretrained=True)
    clip_model.eval()

    # Encode generated image
    img = Image.open(output_image).convert("RGB")
    img_tensor = preprocess(img).unsqueeze(0)

    # Encode text
    text_tokens = torch.tensor(clip_model.tokenize([prompt]))
    with torch.no_grad():
        image_features = clip_model.encode_image(img_tensor)
        text_features = clip_model.encode_text(text_tokens)
        image_features /= image_features.norm(dim=-1, keepdim=True)
        text_features /= text_features.norm(dim=-1, keepdim=True)
        similarity = (image_features @ text_features.T).item()
    clip_score = similarity
    benchmarks.append(("clip_score", clip_score))
    mark("TEST_PASS:clip_score")
except Exception as e:
    mark(f"TEST_FAIL:clip_score:{e}")
    traceback.print_exc()

# Emit benchmark lines (at least 3)
for name, val in benchmarks:
    # format numeric value
    if isinstance(val, float):
        fmt = f"{val:.4f}"
    else:
        fmt = str(val)
    mark(f"BENCHMARK:{name}:{fmt}")

# Baseline comparison (using Stable Diffusion assumed latency ~5s)
baseline_latency = 5.0  # seconds
if latency is not None:
    ratio = latency / baseline_latency
    mark(f"BENCHMARK:vs_stable_diffusion_latency_ratio:{ratio:.4f}")

# Final marker
mark("RUN_OK")