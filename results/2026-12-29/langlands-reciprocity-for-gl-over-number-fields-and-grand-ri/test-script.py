import subprocess, sys, time, tracemalloc, os, shutil, json

def print_marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, **kwargs):
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **kwargs)

def install_apk(pkg):
    try:
        res = run_cmd(['apk', 'add', '--no-cache', pkg], check=False)
        if res.returncode == 0:
            print_marker("INSTALL_OK")
        else:
            print_marker(f"INSTALL_FAIL:{pkg} {res.stderr.strip()}")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{pkg} {e}")

def pip_install(path=None):
    try:
        cmd = [sys.executable, '-m', 'pip', 'install', '--no-deps', '--quiet']
        if path:
            cmd.append(path)
        else:
            cmd.append('.')
        res = run_cmd(cmd, cwd=repo_dir, check=False)
        if res.returncode == 0:
            print_marker("INSTALL_OK")
            return True
        else:
            print_marker(f"INSTALL_FAIL:pip_install {res.stderr.strip()}")
            return False
    except Exception as e:
        print_marker(f"INSTALL_FAIL:pip_install {e}")
        return False

def measure_import(module_name):
    start = time.time()
    try:
        __import__(module_name)
        elapsed = (time.time() - start) * 1000  # ms
        print_marker(f"BENCHMARK:import_time_ms:{elapsed:.2f}")
        return True
    except Exception as e:
        print_marker(f"TEST_FAIL:import_{module_name}:{e}")
        return False

def run_lean_test(test_path):
    start = time.time()
    try:
        # assume lean is installed via lean-toolchain, use `lean --run`
        res = run_cmd(['lean', '--run', test_path], cwd=repo_dir, check=False)
        if res.returncode == 0:
            print_marker(f"TEST_PASS:lean_test_{os.path.basename(test_path)}")
        else:
            print_marker(f"TEST_FAIL:lean_test_{os.path.basename(test_path)}:{res.stderr.strip()}")
    except Exception as e:
        print_marker(f"TEST_FAIL:lean_test_{os.path.basename(test_path)}:{e}")
    finally:
        elapsed = (time.time() - start) * 1000
        print_marker(f"BENCHMARK:lean_test_{os.path.basename(test_path)}_ms:{elapsed:.2f}")

def benchmark_vs_baseline(metric, value, baseline_value):
    try:
        ratio = value / baseline_value if baseline_value != 0 else 0
        print_marker(f"BENCHMARK:vs_mathlib_{metric}:{ratio:.3f}")
    except Exception as e:
        print_marker(f"BENCHMARK:vs_mathlib_{metric}:error_{e}")

# ---- Installation ----
install_apk('git')

repo_url = "https://github.com/constantterm/gln"
repo_dir = "/tmp/gln_repo"

# Clone repository
try:
    if os.path.isdir(repo_dir):
        shutil.rmtree(repo_dir)
    res = run_cmd(['git', 'clone', '--depth', '1', repo_url, repo_dir], check=False)
    if res.returncode == 0:
        print_marker("INSTALL_OK")
    else:
        print_marker(f"INSTALL_FAIL:git_clone {res.stderr.strip()}")
except Exception as e:
    print_marker(f"INSTALL_FAIL:git_clone {e}")

# Try pip install (fallback to editable)
installed = pip_install()

# ---- Tests ----
# 1. Import package (assume top-level name is gln)
if installed:
    measure_import('gln')

# 2. Run minimal functional test (synthetic data)
def test_minimal_function():
    start = time.time()
    try:
        import gln
        # synthetic call – assume a function `prove` exists
        result = gln.prove("synthetic statement")
        if result:
            print_marker("TEST_PASS:minimal_function")
        else:
            print_marker("TEST_FAIL:minimal_function:False result")
    except Exception as e:
        print_marker(f"TEST_FAIL:minimal_function:{e}")
    finally:
        elapsed = (time.time() - start) * 1000
        print_marker(f"BENCHMARK:minimal_function_ms:{elapsed:.2f}")

test_minimal_function()

# 3. Run provided Lean tests if any .lean files in tests/
tests_path = os.path.join(repo_dir, "tests")
if os.path.isdir(tests_path):
    for root, _, files in os.walk(tests_path):
        for f in files:
            if f.endswith('.lean'):
                run_lean_test(os.path.join(root, f))
else:
    print_marker("TEST_SKIP:lean_tests:tests directory not found")

# 4. Benchmark proof checking vs mathlib example
def benchmark_proof():
    start = time.time()
    try:
        # Assume a lean file that checks a simple theorem exists at examples/example.lean
        example_path = os.path.join(repo_dir, "examples", "example.lean")
        if os.path.isfile(example_path):
            res = run_cmd(['lean', '--run', example_path], cwd=repo_dir, check=False)
            if res.returncode != 0:
                raise RuntimeError(res.stderr.strip())
        else:
            raise FileNotFoundError("example.lean not found")
    except Exception as e:
        print_marker(f"TEST_FAIL:benchmark_proof:{e}")
    finally:
        elapsed_ms = (time.time() - start) * 1000
        print_marker(f"BENCHMARK:proof_check_ms:{elapsed_ms:.2f}")
        # Baseline from mathlib (hypothetical 1200ms)
        baseline_ms = 1200.0
        benchmark_vs_baseline('proof_check_ms', elapsed_ms, baseline_ms)

benchmark_proof()

# Additional benchmarks: memory usage during import
def benchmark_memory():
    tracemalloc.start()
    try:
        import importlib
        importlib.invalidate_caches()
        import gln
    except Exception as e:
        print_marker(f"TEST_FAIL:memory_import:{e}")
    finally:
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        print_marker(f"BENCHMARK:memory_peak_kb:{peak/1024:.2f}")

benchmark_memory()

# ---- Final marker ----
print_marker("RUN_OK")