import subprocess, sys, time, tracemalloc, os, json, math, traceback

def run_cmd(cmd, check=False):
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=check)
        return result.returncode, result.stdout, result.stderr
    except Exception as e:
        return 1, "", str(e)

def install_apk(pkg):
    rc, out, err = run_cmd(['apk', 'add', '--no-cache', pkg])
    if rc == 0:
        print("INSTALL_OK")
    else:
        print(f"INSTALL_FAIL:{pkg}:{err.strip() or 'apk install error'}")
    return rc == 0

def pip_install(pkg):
    rc, out, err = run_cmd([sys.executable, '-m', 'pip', 'install', '--no-deps', pkg])
    if rc == 0:
        print("INSTALL_OK")
    else:
        print(f"INSTALL_FAIL:{pkg}:{err.strip() or 'pip install error'}")
    return rc == 0

def git_clone(repo, dest):
    rc, out, err = run_cmd(['git', 'clone', '--depth', '1', repo, dest])
    if rc == 0:
        print("INSTALL_OK")
    else:
        print(f"INSTALL_FAIL:{repo}:{err.strip() or 'git clone error'}")
    return rc == 0

def import_time(module_name):
    start = time.time()
    try:
        __import__(module_name)
        elapsed = time.time() - start
        print(f"BENCHMARK:import_time_ms:{elapsed*1000:.2f}")
        return elapsed
    except Exception as e:
        print(f"TEST_FAIL:import_{module_name}:{e}")
        return None

def measure_latency(func, runs=10):
    timings = []
    for i in range(runs):
        start = time.time()
        try:
            func()
        except Exception as e:
            print(f"TEST_FAIL:latency_run_{i}:{e}")
            continue
        timings.append(time.time() - start)
    if timings:
        avg = sum(timings) / len(timings)
        print(f"BENCHMARK:latency_avg_ms:{avg*1000:.2f}")
        print(f"BENCHMARK:latency_min_ms:{min(timings)*1000:.2f}")
        print(f"BENCHMARK:latency_max_ms:{max(timings)*1000:.2f}")
        return avg
    return None

def main():
    # 1. Install system packages
    install_apk('git')

    repo_url = "https://github.com/riverai/river-1-base"
    clone_dir = "/tmp/river-1-base"

    # 2. Try pip install the package directly
    if not pip_install('river-1-base'):
        # fallback: clone and install editable
        if git_clone(repo_url, clone_dir):
            rc, out, err = run_cmd([sys.executable, '-m', 'pip', 'install', '-e', clone_dir])
            if rc == 0:
                print("INSTALL_OK")
            else:
                print(f"INSTALL_FAIL:editable_install:{err.strip() or 'pip -e install error'}")
        else:
            print("TEST_SKIP:clone_repo:git clone failed")
            print("RUN_OK")
            return

    # 3. Import and measure import time
    import_elapsed = import_time('river_1_base')
    if import_elapsed is None:
        print("RUN_OK")
        return

    # 4. Minimal functional test
    try:
        from river_1_base import RiverModel
        model = RiverModel()
        prompt = "Hello, world!"
        start = time.time()
        output = model.generate(prompt, max_new_tokens=20)
        duration = time.time() - start
        if len(output) < 10:
            raise ValueError("Output too short")
        print(f"TEST_PASS:minimal_inference")
        print(f"BENCHMARK:inference_latency_ms:{duration*1000:.2f}")
    except Exception as e:
        print(f"TEST_FAIL:minimal_inference:{e}")

    # 5. Latency for 10 consecutive requests
    def single_request():
        model.generate("Benchmark test", max_new_tokens=5)

    try:
        avg_latency = measure_latency(single_request, runs=10)
        if avg_latency is not None:
            print(f"TEST_PASS:latency_10_requests")
    except Exception as e:
        print(f"TEST_FAIL:latency_10_requests:{e}")

    # 6. Tokenized input test
    try:
        tokens = model.tokenize("Token test")
        logits = model.forward(tokens)
        if not hasattr(logits, '__len__'):
            raise ValueError("Logits not iterable")
        print("TEST_PASS:tokenized_input")
    except Exception as e:
        print(f"TEST_FAIL:tokenized_input:{e}")

    # 7. Memory usage during inference
    try:
        tracemalloc.start()
        _ = model.generate("Memory test", max_new_tokens=10)
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        print(f"BENCHMARK:memory_peak_kb:{peak/1024:.2f}")
    except Exception as e:
        print(f"TEST_FAIL:memory_measure:{e}")

    # 8. Compare against baseline (LLaMA 3 import time assumed 0.30s)
    baseline_import = 0.30
    if import_elapsed is not None:
        ratio = import_elapsed / baseline_import
        print(f"BENCHMARK:vs_llama3_import_ratio:{ratio:.2f}")

    # Final marker
    print("RUN_OK")

if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        print("RUN_OK")