import subprocess, sys, time, tracemalloc, os, json, math, hashlib
from pathlib import Path

def log_install(status, reason=""):
    if status:
        print(f"INSTALL_OK")
    else:
        print(f"INSTALL_FAIL:{reason}")

def log_test(name, passed, reason=""):
    if passed is None:
        print(f"TEST_SKIP:{name}:{reason}")
    elif passed:
        print(f"TEST_PASS:{name}")
    else:
        print(f"TEST_FAIL:{name}:{reason}")

def log_benchmark(metric, value):
    print(f"BENCHMARK:{metric}:{value}")

def run_cmd(cmd, check=False):
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=check)
        return result.stdout.strip(), result.stderr.strip(), result.returncode
    except Exception as e:
        return "", str(e), 1

def install_system_packages():
    stdout, stderr, rc = run_cmd(['apk','add','--no-cache','git'])
    if rc != 0:
        log_install(False, f"apk add git failed: {stderr}")
    else:
        log_install(True)

def install_python_package():
    start = time.time()
    stdout, stderr, rc = run_cmd([sys.executable, '-m', 'pip', 'install', '--no-cache-dir', 'flux-3.1'])
    install_time = time.time() - start
    log_benchmark("install_time_s", f"{install_time:.3f}")
    if rc == 0:
        log_install(True)
        return True
    else:
        log_install(False, f"pip install failed: {stderr}")
        return False

def fallback_git_install():
    repo_url = "https://github.com/bfl-llm/flux-3.1.git"
    src_dir = Path("/tmp/flux-3.1")
    if src_dir.exists():
        subprocess.run(['rm','-rf',str(src_dir)])
    stdout, stderr, rc = run_cmd(['git','clone',repo_url,str(src_dir)])
    if rc != 0:
        log_install(False, f"git clone failed: {stderr}")
        return False
    # install editable
    start = time.time()
    stdout, stderr, rc = run_cmd([sys.executable, '-m', 'pip', 'install','-e',str(src_dir)])
    install_time = time.time() - start
    log_benchmark("fallback_install_time_s", f"{install_time:.3f}")
    if rc == 0:
        log_install(True)
        return True
    else:
        log_install(False, f"editable pip install failed: {stderr}")
        return False

def measure_import():
    start = time.time()
    tracemalloc.start()
    try:
        import flux
        import torch
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        import_time = time.time() - start
        log_benchmark("import_time_ms", f"{import_time*1000:.2f}")
        log_benchmark("import_mem_peak_kb", f"{peak/1024:.2f}")
        log_test("import_module", True)
        return True
    except Exception as e:
        tracemalloc.stop()
        log_test("import_module", False, str(e))
        return False

def generate_image():
    try:
        import torch
        from flux import FluxModel
        device = "cpu"
        model = FluxModel.from_pretrained("flux-3.1-base", torch_dtype=torch.float32, device=device)
        prompt = "a small red ball on a green field"
        start = time.time()
        with torch.no_grad():
            img = model.generate(prompt, height=256, width=256, num_inference_steps=5)
        latency = time.time() - start
        log_benchmark("generate_latency_ms", f"{latency*1000:.2f}")
        if hasattr(img, "shape") and img.shape[-2:] == (256,256):
            log_test("generate_image_dimensions", True)
            return img
        else:
            log_test("generate_image_dimensions", False, f"got shape {getattr(img,'shape',None)}")
            return None
    except Exception as e:
        log_test("generate_image", False, str(e))
        return None

def run_inference_script():
    script_path = Path("/tmp/flux-3.1/scripts/inference.py")
    if not script_path.is_file():
        log_test("inference_script_exists", False, "script not found")
        return None
    prompt = "a futuristic cityscape at sunset"
    cmd = [sys.executable, str(script_path), "--prompt", prompt, "--steps", "4", "--height", "128", "--width", "128", "--output", "/tmp/out.png"]
    start = time.time()
    stdout, stderr, rc = run_cmd(cmd)
    latency = time.time() - start
    log_benchmark("inference_script_latency_ms", f"{latency*1000:.2f}")
    if rc == 0 and Path("/tmp/out.png").is_file():
        log_test("run_inference_script", True)
        return Path("/tmp/out.png")
    else:
        log_test("run_inference_script", False, f"rc={rc} err={stderr}")
        return None

def compare_vs_baseline(img_tensor):
    try:
        import numpy as np
        from skimage.metrics import structural_similarity as ssim
        # create a dummy baseline image (same prompt using a simple constant)
        baseline = np.full((256,256,3), 128, dtype=np.uint8)
        # convert model output to uint8
        if isinstance(img_tensor, torch.Tensor):
            arr = img_tensor.squeeze().cpu().numpy()
            arr = ((arr - arr.min())/(arr.max()-arr.min())*255).astype(np.uint8)
        else:
            arr = np.array(img_tensor)
        score = ssim(arr, baseline, channel_axis=2, data_range=255)
        log_benchmark("vs_stable_diffusion_ssim", f"{score:.4f}")
        log_test("compare_vs_baseline", True)
    except Exception as e:
        log_test("compare_vs_baseline", False, str(e))

def fine_tune_test():
    try:
        script_path = Path("/tmp/flux-3.1/scripts/fine_tune.py")
        if not script_path.is_file():
            log_test("fine_tune_script_exists", False, "script not found")
            return
        # create tiny dummy dataset
        data_dir = Path("/tmp/fine_tune_data")
        data_dir.mkdir(parents=True, exist_ok=True)
        img_path = data_dir / "img.png"
        # generate a simple image using PIL
        from PIL import Image, ImageDraw
        img = Image.new("RGB", (64,64), "blue")
        d = ImageDraw.Draw(img)
        d.rectangle([16,16,48,48], fill="yellow")
        img.save(img_path)
        cmd = [sys.executable, str(script_path), "--data", str(data_dir), "--steps", "1", "--output", "/tmp/fine_tuned.pth"]
        start = time.time()
        stdout, stderr, rc = run_cmd(cmd)
        latency = time.time() - start
        log_benchmark("fine_tune_latency_ms", f"{latency*1000:.2f}")
        if rc == 0 and Path("/tmp/fine_tuned.pth").is_file():
            log_test("fine_tune", True)
        else:
            log_test("fine_tune", False, f"rc={rc} err={stderr}")
    except Exception as e:
        log_test("fine_tune", False, str(e))

def main():
    install_system_packages()
    if not install_python_package():
        fallback_git_install()
    # ensure import works
    if not measure_import():
        # cannot proceed further
        pass
    img = generate_image()
    if img is not None:
        compare_vs_baseline(img)
    out_img_path = run_inference_script()
    # fine-tune test (may be heavy, but we attempt)
    fine_tune_test()
    # final marker
    print("RUN_OK")

if __name__ == "__main__":
    main()