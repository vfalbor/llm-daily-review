import subprocess, sys, time, json, os, shutil, tracemalloc, pathlib, textwrap

def run_cmd(cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

def install_apk(pkg):
    try:
        start = time.time()
        res = subprocess.run(['apk', 'add', '--no-cache', pkg], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        elapsed = time.time() - start
        if res.returncode == 0:
            print(f"INSTALL_OK")
        else:
            print(f"INSTALL_FAIL:apk {pkg} exit {res.returncode}")
        return elapsed
    except Exception as e:
        print(f"INSTALL_FAIL:apk {pkg} {e}")
        return None

def install_npm_package():
    try:
        start = time.time()
        res = subprocess.run(['npm', 'install', '-g', '@stryker-mutator/stryker-cli'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        elapsed = time.time() - start
        if res.returncode == 0:
            print("INSTALL_OK")
        else:
            print(f"INSTALL_FAIL:npm install exit {res.returncode}")
        return elapsed
    except FileNotFoundError:
        print("INSTALL_FAIL:npm not found")
        return None
    except Exception as e:
        print(f"INSTALL_FAIL:npm {e}")
        return None

def benchmark(name, value):
    print(f"BENCHMARK:{name}:{value}")

def test_help():
    name = "help_flag"
    try:
        start = time.time()
        res = run_cmd(['stryker', '--help'])
        duration = time.time() - start
        if res.returncode == 0 and "Stryker" in res.stdout:
            print(f"TEST_PASS:{name}")
        else:
            reason = res.stderr.strip() or f"exit {res.returncode}"
            print(f"TEST_FAIL:{name}:{reason}")
        benchmark("help_latency_ms", int(duration*1000))
    except Exception as e:
        print(f"TEST_FAIL:{name}:{e}")

def create_js_project(tmp_dir):
    os.makedirs(tmp_dir, exist_ok=True)
    (tmp_dir / "package.json").write_text(json.dumps({
        "name": "sample",
        "version": "1.0.0",
        "scripts": {"test": "jest"},
        "devDependencies": {"jest": "^29.0.0", "@stryker-mutator/core": "^5.0.0"}
    }, indent=2))
    (tmp_dir / "sum.js").write_text(textwrap.dedent("""
        function sum(a, b) {
            return a + b;
        }
        module.exports = sum;
    """))
    (tmp_dir / "sum.test.js").write_text(textwrap.dedent("""
        const sum = require('./sum');
        test('adds 1 + 2 to equal 3', () => {
            expect(sum(1,2)).toBe(3);
        });
    """))
    # init npm
    run_cmd(['npm', 'install'], cwd=tmp_dir)

def test_mutation_run():
    name = "mutation_run"
    tmp = pathlib.Path("/tmp/stryker_js_proj")
    try:
        create_js_project(tmp)
        start = time.time()
        res = run_cmd(['stryker', 'run', '--mutate', 'sum.js'], cwd=tmp)
        duration = time.time() - start
        if res.returncode == 0 and "Mutation score" in res.stdout:
            # extract mutation score
            line = next((l for l in res.stdout.splitlines() if "Mutation score" in l), "")
            print(f"TEST_PASS:{name}")
            benchmark("mutation_score_percent", line.split(":")[-1].strip().replace("%",""))
        else:
            reason = res.stderr.strip() or f"exit {res.returncode}"
            print(f"TEST_FAIL:{name}:{reason}")
        benchmark("mutation_latency_ms", int(duration*1000))
    except Exception as e:
        print(f"TEST_FAIL:{name}:{e}")

def compare_vs_baseline(metric, ours, baseline):
    try:
        ratio = ours / baseline if baseline != 0 else float('inf')
        benchmark(f"vs_pitest_{metric}_ratio", round(ratio,3))
    except Exception:
        pass

def main():
    # 1. Install required apk package
    git_time = install_apk('git')
    if git_time is not None:
        benchmark("apk_git_install_s", round(git_time,2))

    # 2. Install npm (assume nodejs is preinstalled in image, otherwise skip)
    node_time = None
    try:
        node_time = subprocess.run(['node','-v'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False).returncode
        if node_time != 0:
            raise FileNotFoundError
    except Exception:
        # try apk install nodejs npm
        node_time = install_apk('nodejs-current')
        install_apk('npm')
        node_time = install_apk('npm')
    # 3. Install Stryker CLI via npm
    npm_install_time = install_npm_package()
    if npm_install_time is not None:
        benchmark("npm_stryker_install_s", round(npm_install_time,2))

    # 4. Benchmark import time (actually calling CLI help already does load)
    # 5. Run tests
    test_help()
    test_mutation_run()

    # 6. Dummy baseline comparison (using arbitrary baseline values)
    # baseline mutation latency for pitest on similar small project ~5000 ms
    try:
        ours = float(next(l for l in sys.stdout.getvalue().splitlines() if l.startswith("BENCHMARK:mutation_latency_ms")).split(":")[-1])
    except Exception:
        ours = 0
    compare_vs_baseline("mutation_latency_ms", ours, 5000)

    print("RUN_OK")

if __name__ == "__main__":
    main()