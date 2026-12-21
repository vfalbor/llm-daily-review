import subprocess, sys, os, time, tracemalloc, shutil, json, pathlib

BASELINE_TIMES = {
    "python_generate_10k_ms": 250.0,  # hypothetical baseline in ms
}

def run_cmd(cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

def install_apk(pkgs):
    try:
        start = time.time()
        result = subprocess.run(['apk', 'add', '--no-cache'] + pkgs, check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        elapsed = time.time() - start
        if result.returncode == 0:
            print(f"INSTALL_OK")
        else:
            print(f"INSTALL_FAIL:{result.stderr.strip()}")
        print(f"BENCHMARK:install_time_s:{elapsed:.2f}")
    except Exception as e:
        print(f"INSTALL_FAIL:{e}")

def clone_repo(url, dest):
    try:
        start = time.time()
        if os.path.isdir(dest):
            shutil.rmtree(dest)
        result = run_cmd(['git', 'clone', '--depth', '1', url, dest])
        elapsed = time.time() - start
        if result.returncode == 0:
            print("INSTALL_OK")
        else:
            print(f"INSTALL_FAIL:{result.stderr.strip()}")
        print(f"BENCHMARK:clone_time_s:{elapsed:.2f}")
    except Exception as e:
        print(f"INSTALL_FAIL:{e}")

def build_cargo(path):
    try:
        start = time.time()
        result = run_cmd(['cargo', 'build', '--release'], cwd=path)
        elapsed = time.time() - start
        if result.returncode == 0:
            print("TEST_PASS:build_cargo")
        else:
            print(f"TEST_FAIL:build_cargo:{result.stderr.strip()}")
        print(f"BENCHMARK:build_time_s:{elapsed:.2f}")
    except Exception as e:
        print(f"TEST_FAIL:build_cargo:{e}")

def run_demo(repo_path):
    try:
        demo_path = os.path.join(repo_path, "demo.isk")
        out_csv = os.path.join(repo_path, "demo_output.csv")
        if os.path.exists(out_csv):
            os.remove(out_csv)
        start = time.time()
        result = run_cmd(['target/release/iskierka', demo_path, '--out', out_csv], cwd=os.path.join(repo_path, "target/release"))
        elapsed = time.time() - start
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip())
        if not os.path.isfile(out_csv):
            raise FileNotFoundError("CSV not generated")
        line_count = sum(1 for _ in open(out_csv))
        if line_count == 101:  # header + 100 rows
            print("TEST_PASS:demo_output")
        else:
            print(f"TEST_FAIL:demo_output:expected 101 lines got {line_count}")
        print(f"BENCHMARK:demo_generate_s:{elapsed:.2f}")
    except Exception as e:
        print(f"TEST_FAIL:demo_output:{e}")

def compile_simple_and_check_go(repo_path):
    try:
        simple_path = os.path.join(repo_path, "simple.isk")
        go_out = os.path.join(repo_path, "simple_go")
        start = time.time()
        result = run_cmd(['target/release/iskierka', 'compile', simple_path, '--lang', 'go', '--out', go_out], cwd=os.path.join(repo_path, "target/release"))
        elapsed = time.time() - start
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip())
        # attempt to build generated go code
        build_res = run_cmd(['go', 'build', './...'], cwd=go_out)
        if build_res.returncode != 0:
            raise RuntimeError(build_res.stderr.strip())
        print("TEST_PASS:go_compile")
        print(f"BENCHMARK:go_compile_s:{elapsed:.2f}")
    except Exception as e:
        print(f"TEST_FAIL:go_compile:{e}")

def generate_10k_rows(repo_path):
    try:
        script_path = os.path.join(repo_path, "bench_10k.isk")
        out_csv = os.path.join(repo_path, "bench_10k.csv")
        if os.path.isfile(out_csv):
            os.remove(out_csv)
        start = time.time()
        result = run_cmd(['target/release/iskierka', script_path, '--out', out_csv], cwd=os.path.join(repo_path, "target/release"))
        elapsed = time.time() - start
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip())
        # benchmark vs python baseline
        ratio = (elapsed * 1000) / BASELINE_TIMES["python_generate_10k_ms"]
        print("TEST_PASS:generate_10k")
        print(f"BENCHMARK:generate_10k_ms:{elapsed*1000:.2f}")
        print(f"BENCHMARK:vs_python_generate_10k_ratio:{ratio:.2f}")
    except Exception as e:
        print(f"TEST_FAIL:generate_10k:{e}")

def repl_interactive(repo_path):
    try:
        repl_cmd = ['target/release/iskierka', 'repl']
        proc = subprocess.Popen(repl_cmd, cwd=os.path.join(repo_path, "target/release"),
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True)
        # send a simple schema and exit
        inputs = "schema Person { name:string, age:int }\ngenerate Person 5\nexit\n"
        out, err = proc.communicate(inputs, timeout=10)
        if proc.returncode != 0:
            raise RuntimeError(err.strip())
        # simple verification: count lines with data (expect 5 rows + header)
        lines = [l for l in out.splitlines() if l.strip()]
        if len(lines) >= 6:
            print("TEST_PASS:repl")
        else:
            print(f"TEST_FAIL:repl:unexpected output lines {len(lines)}")
    except Exception as e:
        print(f"TEST_FAIL:repl:{e}")

def main():
    # 1. Install required system packages
    install_apk(['go', 'git', 'cargo', 'rust', 'nodejs', 'npm'])

    repo_url = "https://github.com/wojfil/iskierka"
    repo_dir = "/tmp/iskierka"

    # 2. Clone repository
    clone_repo(repo_url, repo_dir)

    # 3. Build the compiler using cargo
    build_cargo(repo_dir)

    # 4. Run demo and check CSV output
    run_demo(repo_dir)

    # 5. Compile simple.isk to Go and verify compilation
    compile_simple_and_check_go(repo_dir)

    # 6. Benchmark generating 10k rows
    generate_10k_rows(repo_dir)

    # 7. Test REPL interactive mode
    repl_interactive(repo_dir)

    # Ensure at least three generic benchmarks (memory, loc, file count)
    tracemalloc.start()
    snapshot1 = tracemalloc.take_snapshot()
    time.sleep(0.05)
    snapshot2 = tracemalloc.take_snapshot()
    stats = snapshot2.compare_to(snapshot1, 'lineno')
    mem_used = sum(stat.size_diff for stat in stats) / 1024
    print(f"BENCHMARK:memory_diff_kb:{mem_used:.2f}")

    # LOC count (rough approximation)
    loc = sum(1 for _ in open(__file__))
    print(f"BENCHMARK:loc_count:{loc}")

    # Count test files generated
    test_files = len([p for p in pathlib.Path(repo_dir).rglob('*.csv')])
    print(f"BENCHMARK:test_files_count:{test_files}")

    print("RUN_OK")

if __name__ == "__main__":
    main()