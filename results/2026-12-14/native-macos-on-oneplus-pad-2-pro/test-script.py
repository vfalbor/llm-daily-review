#!/usr/bin/env python3
import subprocess, sys, os, time, tracemalloc, json, pathlib, re, shlex
from collections import Counter

def run_cmd(cmd, **kwargs):
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False, **kwargs)
        return result
    except Exception as e:
        return None

def print_marker(line):
    print(line, flush=True)

def install_system_pkg(pkg):
    start = time.time()
    res = run_cmd(['apk', 'add', '--no-cache', pkg])
    elapsed = time.time() - start
    if res and res.returncode == 0:
        print_marker(f"INSTALL_OK")
    else:
        reason = (res.stderr.strip() if res else str(e))
        print_marker(f"INSTALL_FAIL:{reason}")
    print_marker(f"BENCHMARK:install_{pkg}_time_s:{elapsed:.3f}")

def clone_repo(url, dest):
    start = time.time()
    if os.path.isdir(dest):
        subprocess.run(['rm', '-rf', dest])
    res = run_cmd(['git', 'clone', '--depth', '1', url, dest])
    elapsed = time.time() - start
    if res and res.returncode == 0:
        print_marker("TEST_PASS:clone_repo")
    else:
        reason = res.stderr.strip() if res else "git clone failed"
        print_marker(f"TEST_FAIL:clone_repo:{reason}")
    print_marker(f"BENCHMARK:clone_time_s:{elapsed:.3f}")
    return res and res.returncode == 0

def count_source_files(root):
    start = time.time()
    cnt = 0
    langs = Counter()
    for dirpath, _, filenames in os.walk(root):
        for f in filenames:
            ext = pathlib.Path(f).suffix.lower()
            if ext in {'.c', '.cpp', '.py', '.go', '.rs', '.java', '.js', '.sh'}:
                cnt += 1
                langs[ext] += 1
    elapsed = time.time() - start
    print_marker(f"BENCHMARK:source_file_count:{cnt}")
    print_marker(f"BENCHMARK:source_langs:{json.dumps(dict(langs))}")
    print_marker(f"BENCHMARK:count_files_time_s:{elapsed:.3f}")
    return cnt, langs

def find_and_run_python_examples(root):
    start_total = time.time()
    examples = []
    for dirpath, _, filenames in os.walk(root):
        for f in filenames:
            if f.endswith('.py'):
                examples.append(os.path.join(dirpath, f))
    if not examples:
        print_marker("TEST_SKIP:python_examples:No Python files found")
        return
    for ex in examples:
        start = time.time()
        tracemalloc.start()
        res = run_cmd(['python3', ex])
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        elapsed = time.time() - start
        if res and res.returncode == 0:
            print_marker(f"TEST_PASS:run_python_example:{os.path.relpath(ex, root)}")
        else:
            reason = res.stderr.strip() if res else "execution failed"
            print_marker(f"TEST_FAIL:run_python_example:{os.path.relpath(ex, root)}:{reason}")
        print_marker(f"BENCHMARK:python_example_{os.path.basename(ex)}_time_s:{elapsed:.3f}")
        print_marker(f"BENCHMARK:python_example_{os.path.basename(ex)}_mem_peak_bytes:{peak}")
    total_elapsed = time.time() - start_total
    print_marker(f"BENCHMARK:python_examples_total_time_s:{total_elapsed:.3f}")

def benchmark_vs_baseline(metric_name, ours, baseline):
    try:
        ratio = ours / baseline if baseline != 0 else 0
        print_marker(f"BENCHMARK:vs_{baseline_name}_{metric_name}:{ratio:.3f}")
    except Exception:
        pass

def main():
    # 1. Install required system packages
    install_system_pkg('git')

    repo_url = "https://github.com/yzddmr6/onepluspad-2pro-macos"
    workdir = "/tmp/onepluspad_repo"
    if not clone_repo(repo_url, workdir):
        # cannot proceed further
        print_marker("TEST_SKIP:count_files:Clone failed")
        print_marker("TEST_SKIP:python_examples:Clone failed")
        print_marker("RUN_OK")
        return

    # 2. Count source files and languages
    cnt, langs = count_source_files(workdir)

    # 3. Attempt to run any python examples
    find_and_run_python_examples(workdir)

    # 4. Simulate build script benchmark (we cannot actually build macOS image)
    start = time.time()
    build_script = os.path.join(workdir, "build.sh")
    if os.path.isfile(build_script):
        res = run_cmd(['sh', build_script])
        elapsed = time.time() - start
        if res and res.returncode == 0:
            print_marker("TEST_PASS:run_build_script")
        else:
            reason = res.stderr.strip() if res else "build script failed"
            print_marker(f"TEST_FAIL:run_build_script:{reason}")
        print_marker(f"BENCHMARK:build_script_time_s:{elapsed:.3f}")
    else:
        print_marker("TEST_SKIP:run_build_script:No build script found")
        print_marker("BENCHMARK:build_script_time_s:0")

    # 5. Benchmark placeholder CPU task vs baseline (e.g., Android-x86)
    # Simple CPU bound task: calculate fib(35)
    def fib(n):
        a, b = 0, 1
        for _ in range(n):
            a, b = b, a + b
        return a
    start = time.time()
    fib_val = fib(35)
    elapsed = time.time() - start
    print_marker(f"BENCHMARK:cpu_fib35_time_s:{elapsed:.3f}")

    # baseline value (hardcoded example)
    baseline_name = "android_x86"
    baseline_fib_time = 0.12  # seconds (example)
    benchmark_vs_baseline("cpu_fib35_ratio", elapsed, baseline_fib_time)

    # Final marker
    print_marker("RUN_OK")

if __name__ == "__main__":
    main()