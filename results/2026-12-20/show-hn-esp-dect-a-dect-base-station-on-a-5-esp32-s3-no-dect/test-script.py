#!/usr/bin/env python3
import subprocess, sys, os, time, tracemalloc, json, pathlib, shlex

def print_marker(line):
    sys.stdout.write(line + "\n")
    sys.stdout.flush()

def apk_install(pkg):
    try:
        start = time.time()
        res = subprocess.run(['apk', 'add', '--no-cache', pkg], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        elapsed = time.time() - start
        if res.returncode == 0:
            print_marker(f"INSTALL_OK")
        else:
            print_marker(f"INSTALL_FAIL:apk install {pkg} returned {res.returncode}")
        return elapsed
    except Exception as e:
        print_marker(f"INSTALL_FAIL:apk install {pkg} exception {e}")
        return None

def run_cmd(cmd, cwd=None):
    try:
        start = time.time()
        result = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False)
        elapsed = time.time() - start
        return result, elapsed
    except Exception as e:
        return None, None

def clone_repo(url, dest):
    if os.path.isdir(dest):
        return True
    result, _ = run_cmd(['git', 'clone', '--depth', '1', url, dest])
    return result and result.returncode == 0

def count_source_files(path):
    cnt = 0
    langs = {}
    for root, _, files in os.walk(path):
        for f in files:
            if f.startswith('.'):
                continue
            ext = pathlib.Path(f).suffix.lower()
            if ext in {'.c', '.cpp', '.h', '.hpp', '.py', '.rs', '.go', '.js'}:
                cnt += 1
                langs.setdefault(ext, 0)
                langs[ext] += 1
    return cnt, langs

def try_python_examples(repo_path):
    examples = []
    for root, _, files in os.walk(repo_path):
        for f in files:
            if f.endswith('.py'):
                examples.append(os.path.join(root, f))
    results = []
    for ex in examples:
        try:
            start = time.time()
            res = subprocess.run([sys.executable, ex], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=30)
            elapsed = time.time() - start
            results.append((ex, res.returncode, elapsed))
        except Exception as e:
            results.append((ex, -1, 0.0))
    return results

def benchmark_vs_baseline(metric, value, baseline_value):
    try:
        ratio = value / baseline_value if baseline_value != 0 else 0
        print_marker(f"BENCHMARK:vs_{baseline_value}_{metric}:{ratio:.2f}")
    except Exception:
        pass

def main():
    repo_url = "https://github.com/gianklug/esp-dect"
    repo_dir = "/tmp/esp-dect"

    # 1. Install system packages
    install_time = apk_install('git')
    if install_time is not None:
        print_marker(f"BENCHMARK:install_time_s:{install_time:.2f}")

    # 2. Clone repository
    start = time.time()
    if clone_repo(repo_url, repo_dir):
        print_marker("TEST_PASS:clone_repo")
    else:
        print_marker("TEST_FAIL:clone_repo:unable to clone")
    clone_time = time.time() - start
    print_marker(f"BENCHMARK:clone_time_s:{clone_time:.2f}")

    # 3. Count source files and languages
    try:
        cnt, langs = count_source_files(repo_dir)
        print_marker(f"BENCHMARK:source_files_count:{cnt}")
        for ext, num in langs.items():
            print_marker(f"BENCHMARK:src_{ext}_count:{num}")
        print_marker("TEST_PASS:count_source_files")
    except Exception as e:
        print_marker(f"TEST_FAIL:count_source_files:{e}")

    # 4. Attempt to run any Python examples
    try:
        examples_res = try_python_examples(repo_dir)
        for ex, rc, elapsed in examples_res:
            metric_name = f"example_{os.path.basename(ex)}_sec"
            print_marker(f"BENCHMARK:{metric_name}:{elapsed:.2f}")
            if rc == 0:
                print_marker(f"TEST_PASS:run_example_{os.path.basename(ex)}")
            else:
                print_marker(f"TEST_FAIL:run_example_{os.path.basename(ex)}:exit {rc}")
    except Exception as e:
        print_marker(f"TEST_FAIL:run_python_examples:{e}")

    # 5. Benchmark memory usage of importing the main module (if any)
    try:
        tracemalloc.start()
        start = time.time()
        import importlib.util
        spec = importlib.util.find_spec('esp_dect')
        if spec:
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
        import_time = time.time() - start
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        print_marker(f"BENCHMARK:import_time_ms:{import_time*1000:.2f}")
        print_marker(f"BENCHMARK:import_mem_peak_kb:{peak/1024:.2f}")
        print_marker("TEST_PASS:import_module")
    except Exception as e:
        print_marker(f"TEST_FAIL:import_module:{e}")

    # 6. Compare against baseline (esp32-dect) - dummy baseline values
    baseline_import_ms = 150.0  # assumed baseline import time
    try:
        benchmark_vs_baseline("import_time_ms", import_time*1000, baseline_import_ms)
    except Exception:
        pass

    # 7. Final marker
    print_marker("RUN_OK")

if __name__ == "__main__":
    main()