#!/usr/bin/env python3
import subprocess, sys, os, time, tracemalloc, json, shlex, pathlib, shutil, statistics

def log(msg):
    print(msg, flush=True)

def apk_add(pkg):
    try:
        res = subprocess.run(['apk', 'add', '--no-cache', pkg], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        if res.returncode == 0:
            log(f"INSTALL_OK | INSTALL_FAIL:{pkg}:none")
        else:
            log(f"INSTALL_OK | INSTALL_FAIL:{pkg}:apk_return_{res.returncode}")
    except Exception as e:
        log(f"INSTALL_OK | INSTALL_FAIL:{pkg}:{e}")

def run_cmd(cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False)

def measure_import(module_name):
    start = time.time()
    tracemalloc.start()
    try:
        __import__(module_name)
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        elapsed = (time.time() - start) * 1000  # ms
        log(f"BENCHMARK:import_time_ms:{elapsed:.2f}")
        log(f"BENCHMARK:import_mem_peak_kb:{peak/1024:.2f}")
        return True
    except Exception as e:
        tracemalloc.stop()
        log(f"TEST_FAIL:import_{module_name}:{e}")
        return False

def clone_repo(url, dest):
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    res = run_cmd(['git', 'clone', '--depth', '1', url, dest])
    if res.returncode != 0:
        log(f"TEST_FAIL:clone_repo:{res.stderr.strip()}")
        return False
    return True

def pip_install(path):
    res = run_cmd([sys.executable, '-m', 'pip', 'install', '-e', '.'], cwd=path)
    if res.returncode != 0:
        log(f"TEST_FAIL:pip_install:{res.stderr.strip()}")
        return False
    return True

def run_doppio_check(repo_path, lean_file):
    # assume entry point is `doppio` script installed by pip
    cmd = ['doppio', lean_file]
    start = time.time()
    res = run_cmd(cmd, cwd=repo_path)
    elapsed = (time.time() - start) * 1000
    if res.returncode == 0:
        log(f"TEST_PASS:run_doppio_check")
        log(f"BENCHMARK:doppio_check_latency_ms:{elapsed:.2f}")
        return True, elapsed
    else:
        log(f"TEST_FAIL:run_doppio_check:{res.stderr.strip()}")
        log(f"BENCHMARK:doppio_check_latency_ms:{elapsed:.2f}")
        return False, elapsed

def run_lean_check(repo_path, lean_file):
    # fallback to lean binary if present; assume `lean` is in PATH
    cmd = ['lean', lean_file]
    start = time.time()
    res = run_cmd(cmd, cwd=repo_path)
    elapsed = (time.time() - start) * 1000
    if res.returncode == 0:
        log(f"TEST_PASS:run_lean_check")
        log(f"BENCHMARK:lean_check_latency_ms:{elapsed:.2f}")
        return True, elapsed
    else:
        log(f"TEST_FAIL:run_lean_check:{res.stderr.strip()}")
        log(f"BENCHMARK:lean_check_latency_ms:{elapsed:.2f}")
        return False, elapsed

def run_test_suite(repo_path):
    # try to run pytest if present
    cmd = [sys.executable, '-m', 'pytest']
    start = time.time()
    res = run_cmd(cmd, cwd=repo_path)
    elapsed = (time.time() - start) * 1000
    if res.returncode == 0:
        log(f"TEST_PASS:test_suite")
        log(f"BENCHMARK:test_suite_time_ms:{elapsed:.2f}")
        return True
    else:
        log(f"TEST_FAIL:test_suite:{res.stderr.strip()}")
        log(f"BENCHMARK:test_suite_time_ms:{elapsed:.2f}")
        return False

def main():
    # 1. Install system packages
    apk_add('git')
    # 2. Clone repo
    repo_url = 'https://github.com/leanprover/doppio'
    repo_dir = '/tmp/doppio'
    if not clone_repo(repo_url, repo_dir):
        log("TEST_SKIP:clone_repo:could_not_clone")
    # 3. Install Python package
    if not pip_install(repo_dir):
        log("TEST_SKIP:pip_install:install_failed")
    # 4. Measure import time
    if not measure_import('doppio'):
        log("TEST_SKIP:import:doppio")
    # 5. Prepare a minimal Lean file
    lean_code = """
def add (a b : Nat) : Nat := a + b

example : add 2 3 = 5 := rfl
"""
    lean_path = os.path.join(repo_dir, 'test.lean')
    try:
        with open(lean_path, 'w') as f:
            f.write(lean_code)
    except Exception as e:
        log(f"TEST_FAIL:create_lean_file:{e}")
    # 6. Run Doppio on the file
    doppio_ok, doppio_time = run_doppio_check(repo_dir, 'test.lean')
    # 7. Run Lean on the same file as baseline
    lean_ok, lean_time = run_lean_check(repo_dir, 'test.lean')
    # 8. Benchmark vs baseline
    if doppio_time and lean_time:
        ratio = doppio_time / lean_time if lean_time != 0 else float('inf')
        log(f"BENCHMARK:vs_lean_check_latency_ratio:{ratio:.3f}")
    # 9. Run provided test suite
    run_test_suite(repo_dir)
    # 10. Emit final marker
    log("RUN_OK")

if __name__ == '__main__':
    main()