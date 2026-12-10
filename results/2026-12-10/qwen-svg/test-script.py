import subprocess, sys, time, tracemalloc, traceback, os, json

def run_cmd(cmd, **kwargs):
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **kwargs)
        return result.returncode, result.stdout.strip(), result.stderr.strip()
    except Exception as e:
        return 1, "", str(e)

def print_marker(line):
    print(line, flush=True)

def install_apk():
    rc, out, err = run_cmd(['apk', 'add', '--no-cache', 'git'])
    if rc == 0:
        print_marker("INSTALL_OK")
    else:
        print_marker(f"INSTALL_FAIL:apk git install error: {err}")

def pip_install(package):
    start = time.time()
    rc, out, err = run_cmd([sys.executable, '-m', 'pip', 'install', '--quiet', package])
    elapsed = time.time() - start
    if rc == 0:
        print_marker(f"INSTALL_OK")
    else:
        print_marker(f"INSTALL_FAIL:pip install {package} error: {err}")
    return rc == 0, elapsed

def git_clone(repo, dest):
    rc, out, err = run_cmd(['git', 'clone', '--depth', '1', repo, dest])
    if rc != 0:
        print_marker(f"INSTALL_FAIL:git clone error: {err}")
        return False
    return True

def pip_install_editable(path):
    rc, out, err = run_cmd([sys.executable, '-m', 'pip', 'install', '-e', path])
    if rc != 0:
        print_marker(f"INSTALL_FAIL:pip install -e {path} error: {err}")
        return False
    return True

def benchmark(name, value):
    print_marker(f"BENCHMARK:{name}:{value}")

def run_test(name, func):
    try:
        func()
        print_marker(f"TEST_PASS:{name}")
    except Exception as e:
        tb = traceback.format_exc().replace('\n', '\\n')
        print_marker(f"TEST_FAIL:{name}:{tb}")

def main():
    # 1. System packages
    install_apk()

    # 2. Install qwen-svg via pip
    install_success, install_time = pip_install('qwen-svg')
    benchmark('install_time_s', round(install_time, 2))

    # fallback to git if pip failed
    if not install_success:
        repo = 'https://github.com/QwenLM/Qwen-SVG.git'
        src_dir = '/tmp/qwen-svg'
        if git_clone(repo, src_dir):
            if pip_install_editable(src_dir):
                install_success = True

    # 3. Import and load model benchmark
    import_time = None
    model = None
    try:
        t0 = time.time()
        import qwen_svg
        import_time = (time.time() - t0) * 1000  # ms
        benchmark('import_time_ms', round(import_time, 2))
    except Exception as e:
        print_marker(f"TEST_FAIL:import_module:{e}")
    
    # 4. Load model
    try:
        t0 = time.time()
        model = qwen_svg.load_model('qwen-svg')
        load_time = (time.time() - t0) * 1000
        benchmark('model_load_time_ms', round(load_time, 2))
        print_marker("TEST_PASS:model_load")
    except Exception as e:
        print_marker(f"TEST_FAIL:model_load:{e}")

    # 5. Single generation test
    def single_gen():
        img = model.generate('A sunset over a lake')
        if not hasattr(img, 'shape'):
            raise AssertionError('Result has no shape attribute')
        if img.shape[2] not in (3, 4):
            raise AssertionError(f'Unexpected channel count: {img.shape[2]}')
    run_test('single_generation', single_gen)

    # 6. Latency benchmark over 10 prompts
    prompts = [f'Prompt {i}' for i in range(10)]
    latencies = []
    try:
        for p in prompts:
            t0 = time.time()
            _ = model.generate(p)
            lat = (time.time() - t0) * 1000
            latencies.append(lat)
        avg_latency = sum(latencies) / len(latencies)
        benchmark('inference_latency_ms', round(avg_latency, 2))
        print_marker("TEST_PASS:inference_latency")
    except Exception as e:
        print_marker(f"TEST_FAIL:inference_latency:{e}")

    # 7. Memory usage during a generation
    try:
        tracemalloc.start()
        _ = model.generate('Memory test')
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        benchmark('memory_peak_kb', round(peak / 1024, 2))
        print_marker("TEST_PASS:memory_usage")
    except Exception as e:
        print_marker(f"TEST_FAIL:memory_usage:{e}")

    # 8. Baseline comparison (using Stable Diffusion approximate latency 200ms)
    baseline_latency = 200.0
    if 'avg_latency' in locals():
        ratio = avg_latency / baseline_latency
        benchmark('vs_stable_diffusion_latency_ratio', round(ratio, 3))

    # Ensure at least three benchmarks (install, import, inference already)
    # Final marker
    print_marker("RUN_OK")

if __name__ == "__main__":
    main()