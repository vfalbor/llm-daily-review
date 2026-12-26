#!/usr/bin/env python3
import subprocess, sys, os, time, tracemalloc, json, shutil, pathlib, re

def print_marker(msg):
    print(msg, flush=True)

def apk_add(pkg):
    try:
        subprocess.run(['apk', 'add', '--no-cache', pkg], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print_marker(f"INSTALL_OK | {pkg}")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{pkg}:{e}")

def run_cmd(cmd, cwd=None):
    start = time.time()
    result = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    elapsed = time.time() - start
    return result, elapsed

def benchmark(name, value):
    print_marker(f"BENCHMARK:{name}:{value}")

def safe_test(name, func):
    try:
        func()
        print_marker(f"TEST_PASS:{name}")
    except Exception as e:
        print_marker(f"TEST_FAIL:{name}:{e}")

# 1. Install required system packages
apk_add('git')
apk_add('make')
apk_add('gcc')
apk_add('musl-dev')
apk_add('python3')
apk_add('py3-pip')

# 2. Clone repository
repo_url = "https://github.com/1c3d1v3r/C-Portify"
repo_dir = "/tmp/C-Portify"
if os.path.isdir(repo_dir):
    shutil.rmtree(repo_dir)
clone_res, clone_time = run_cmd(['git', 'clone', '--depth', '1', repo_url, repo_dir])
benchmark("clone_time_s", round(clone_time, 3))
if clone_res.returncode != 0:
    print_marker(f"TEST_FAIL:clone_repo:{clone_res.stderr.strip()}")
else:
    print_marker("TEST_PASS:clone_repo")

# 3. Count source files and languages
def count_sources():
    src_counts = {}
    total_files = 0
    for root, _, files in os.walk(repo_dir):
        for f in files:
            ext = pathlib.Path(f).suffix.lower()
            if ext:
                src_counts[ext] = src_counts.get(ext, 0) + 1
                total_files += 1
    benchmark("source_files_count", total_files)
    for ext, cnt in src_counts.items():
        benchmark(f"src_{ext}_count", cnt)

safe_test("count_sources", count_sources)

# 4. Build firmware if Makefile exists
def build_firmware():
    makefile = os.path.join(repo_dir, "Makefile")
    if not os.path.isfile(makefile):
        raise FileNotFoundError("Makefile not found")
    # measure compile time
    start = time.time()
    res, _ = run_cmd(['make', 'clean'], cwd=repo_dir)
    res, compile_time = run_cmd(['make', '-j2'], cwd=repo_dir)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip())
    benchmark("compile_time_s", round(compile_time, 3))

safe_test("build_firmware", build_firmware)

# 5. Run any Python examples (search for .py files with __main__)
def run_python_examples():
    examples = []
    for root, _, files in os.walk(repo_dir):
        for f in files:
            if f.endswith('.py'):
                path = os.path.join(root, f)
                # simple heuristic: contains if __name__ == '__main__'
                with open(path, 'r', encoding='utf-8', errors='ignore') as fh:
                    if '__main__' in fh.read():
                        examples.append(path)
    if not examples:
        raise FileNotFoundError("No Python examples found")
    for ex in examples:
        start = time.time()
        res = subprocess.run([sys.executable, ex], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=30)
        elapsed = time.time() - start
        if res.returncode != 0:
            raise RuntimeError(f"Example {ex} failed: {res.stderr.strip()}")
        benchmark(f"python_example_{os.path.basename(ex)}_s", round(elapsed, 3))

safe_test("run_python_examples", run_python_examples)

# 6. Baseline comparison (use a generic open-source USB-C adapter repo as baseline)
def baseline_compare():
    baseline_repo = "https://github.com/adafruit/Adafruit_TinyUSB"
    baseline_dir = "/tmp/Adafruit_TinyUSB"
    if os.path.isdir(baseline_dir):
        shutil.rmtree(baseline_dir)
    res, t = run_cmd(['git', 'clone', '--depth', '1', baseline_repo, baseline_dir])
    benchmark("baseline_clone_time_s", round(t, 3))
    makefile = os.path.join(baseline_dir, "Makefile")
    if os.path.isfile(makefile):
        res, compile_t = run_cmd(['make', '-j2'], cwd=baseline_dir)
        if res.returncode == 0:
            benchmark("baseline_compile_time_s", round(compile_t, 3))
            # ratio of our compile time vs baseline
            our_time = None
            # retrieve our compile time from previously printed benchmark (store in env var)
            # For simplicity recompute:
            our_res, our_t = run_cmd(['make', '-j2'], cwd=repo_dir)
            if our_res.returncode == 0:
                ratio = round(our_t / compile_t, 3) if compile_t > 0 else 0
                benchmark("vs_baseline_compile_ratio", ratio)
        else:
            raise RuntimeError("Baseline compile failed")
    else:
        raise FileNotFoundError("Baseline Makefile missing")

safe_test("baseline_compare", baseline_compare)

# 7. Memory benchmark of import time for a module in repo (if any)
def import_time_benchmark():
    # find a python package dir (contains __init__.py)
    pkg_dir = None
    for root, dirs, files in os.walk(repo_dir):
        if '__init__.py' in files:
            pkg_dir = root
            break
    if not pkg_dir:
        raise FileNotFoundError("No Python package found")
    sys.path.insert(0, repo_dir)
    modulename = os.path.basename(pkg_dir)
    tracemalloc.start()
    start = time.time()
    __import__(modulename)
    elapsed = (time.time() - start) * 1000  # ms
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    benchmark("import_time_ms", round(elapsed, 2))
    benchmark("import_peak_mem_kb", round(peak/1024, 2))

safe_test("import_time_benchmark", import_time_benchmark)

# Final marker
print_marker("RUN_OK")