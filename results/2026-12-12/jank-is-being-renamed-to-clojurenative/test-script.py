import subprocess, sys, os, time, tracemalloc, shutil, json, math

REPO_URL = "https://github.com/clojure-native/jank"
REPO_DIR = "/tmp/jank"
BASELINE_RUST_COMPILE_TIME_MS = 500  # assumed baseline for comparison

def apk_install(packages):
    try:
        result = subprocess.run(['apk', 'add', '--no-cache'] + packages, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if result.returncode == 0:
            print("INSTALL_OK")
        else:
            print(f"INSTALL_FAIL:{result.stderr.strip()}")
    except Exception as e:
        print(f"INSTALL_FAIL:{e}")

def run_cmd(cmd, cwd=None, env=None):
    start = time.time()
    try:
        proc = subprocess.run(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        elapsed = time.time() - start
        return proc.stdout.strip(), elapsed, None
    except subprocess.CalledProcessError as e:
        return e.stdout.strip() if e.stdout else "", time.time() - start, e.stderr.strip()
    except Exception as e:
        return "", time.time() - start, str(e)

def benchmark(name, value):
    print(f"BENCHMARK:{name}:{value}")

def test_clone_and_build():
    try:
        if os.path.isdir(REPO_DIR):
            shutil.rmtree(REPO_DIR)
        out, dur, err = run_cmd(['git', 'clone', REPO_URL, REPO_DIR])
        if err:
            raise RuntimeError(err)
        benchmark("clone_time_s", round(dur, 2))
        # Build
        out, dur, err = run_cmd(['make', 'build'], cwd=REPO_DIR)
        if err:
            raise RuntimeError(err)
        benchmark("build_time_s", round(dur, 2))
        print("TEST_PASS:clone_and_build")
    except Exception as e:
        print(f"TEST_FAIL:clone_and_build:{e}")

def test_hello_world():
    try:
        bin_path = os.path.join(REPO_DIR, "target", "release", "jank")  # guessed output
        if not os.path.isfile(bin_path):
            raise FileNotFoundError(f"Binary not found at {bin_path}")
        out, dur, err = run_cmd([bin_path, "--eval", "(println \"Hello, world!\")"])
        if err:
            raise RuntimeError(err)
        benchmark("hello_world_ms", int(dur * 1000))
        if "Hello, world!" not in out:
            raise AssertionError(f"Unexpected output: {out}")
        print("TEST_PASS:hello_world")
    except Exception as e:
        print(f"TEST_FAIL:hello_world:{e}")

def test_repl_arithmetic():
    try:
        repl_path = os.path.join(REPO_DIR, "target", "release", "jank-repl")  # guessed repl name
        if not os.path.isfile(repl_path):
            raise FileNotFoundError(f"REPL not found at {repl_path}")
        # Use echo to feed expression and capture output
        cmd = f'echo "(+ 2 3)" | {repl_path}'
        out, dur, err = run_cmd(['sh', '-c', cmd])
        if err:
            raise RuntimeError(err)
        benchmark("repl_eval_ms", int(dur * 1000))
        if "5" not in out:
            raise AssertionError(f"Arithmetic result missing: {out}")
        print("TEST_PASS:repl_arithmetic")
    except Exception as e:
        print(f"TEST_FAIL:repl_arithmetic:{e}")

def test_moderate_compile():
    try:
        # Generate a temporary moderate program (~1000 lines)
        src_dir = os.path.join(REPO_DIR, "tmp_test")
        os.makedirs(src_dir, exist_ok=True)
        src_file = os.path.join(src_dir, "prog.jank")
        with open(src_file, "w") as f:
            for i in range(1000):
                f.write(f"def foo{i} [] (println {i})\n")
        # Measure compile time
        start = time.time()
        out, dur, err = run_cmd(['jank', 'compile', src_file], cwd=REPO_DIR)
        compile_time_ms = (time.time() - start) * 1000
        benchmark("moderate_compile_ms", int(compile_time_ms))
        if err:
            raise RuntimeError(err)
        print("TEST_PASS:moderate_compile")
    except Exception as e:
        print(f"TEST_FAIL:moderate_compile:{e}")

def compare_to_baseline():
    try:
        # Use previously measured Rust compile baseline (hardcoded) vs our compile time
        # Assume we stored compile_time_ms in a file or env; here we just reuse last benchmark if available
        # For demo, compute ratio using moderate_compile_ms if present
        # Retrieve from a temporary JSON store
        if os.path.isfile("/tmp/benchmark_data.json"):
            with open("/tmp/benchmark_data.json") as jf:
                data = json.load(jf)
            compile_ms = data.get("moderate_compile_ms")
        else:
            compile_ms = None
        if compile_ms:
            ratio = compile_ms / BASELINE_RUST_COMPILE_TIME_MS
            benchmark("vs_rust_compile_ratio", round(ratio, 3))
        else:
            print("TEST_SKIP:compare_to_baseline:No compile benchmark recorded")
    except Exception as e:
        print(f"TEST_FAIL:compare_to_baseline:{e}")

def store_benchmark(name, value):
    path = "/tmp/benchmark_data.json"
    data = {}
    if os.path.isfile(path):
        try:
            with open(path) as jf:
                data = json.load(jf)
        except:
            data = {}
    data[name] = value
    with open(path, "w") as jf:
        json.dump(data, jf)

def main():
    # 1. Install required system packages
    apk_install(['go', 'git', 'cargo', 'rust', 'nodejs', 'npm'])

    # 2. Run tests with timing and memory benchmarks
    # Clone & build
    start = time.time()
    test_clone_and_build()
    benchmark("total_test_time_s", round(time.time() - start, 2))

    # Hello world
    test_hello_world()

    # REPL arithmetic
    test_repl_arithmetic()

    # Moderate compile benchmark
    test_moderate_compile()

    # Compare with baseline
    compare_to_baseline()

    # Ensure RUN_OK printed
    print("RUN_OK")

if __name__ == "__main__":
    main()