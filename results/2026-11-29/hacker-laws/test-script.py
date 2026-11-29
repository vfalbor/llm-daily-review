#!/usr/bin/env python3
import subprocess, sys, time, os, shutil, tempfile, tracemalloc, json, pathlib

def apk_add(pkgs):
    try:
        subprocess.run(['apk', 'add', '--no-cache'] + pkgs, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print("INSTALL_OK")
    except Exception as e:
        print(f"INSTALL_FAIL:{e}")

def run_cmd(cmd, cwd=None):
    start = time.time()
    try:
        result = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False)
        elapsed = time.time() - start
        return result, elapsed
    except Exception as e:
        return None, time.time() - start

def benchmark(name, value):
    print(f"BENCHMARK:{name}:{value}")

def test_install():
    name = "install_hacker_laws"
    try:
        # measure apk install time (already done)
        start = time.time()
        # try pip install directly from git
        res, _ = run_cmd([sys.executable, "-m", "pip", "install", "git+https://github.com/dwmkerr/hacker-laws.git"])
        if res and res.returncode == 0:
            elapsed = time.time() - start
            benchmark("install_time_s", round(elapsed, 3))
            print(f"TEST_PASS:{name}")
            return True
        # fallback: git clone then pip -e .
        tmp = tempfile.mkdtemp()
        clone_res, _ = run_cmd(["git", "clone", "https://github.com/dwmkerr/hacker-laws.git", tmp])
        if clone_res and clone_res.returncode == 0:
            pip_res, _ = run_cmd([sys.executable, "-m", "pip", "install", "-e", "."], cwd=tmp)
            if pip_res and pip_res.returncode == 0:
                elapsed = time.time() - start
                benchmark("install_time_s", round(elapsed, 3))
                print(f"TEST_PASS:{name}")
                shutil.rmtree(tmp, ignore_errors=True)
                return True
        print(f"TEST_FAIL:{name}:install_failed")
        return False
    except Exception as e:
        print(f"TEST_FAIL:{name}:{e}")
        return False

def test_help():
    name = "cli_help"
    try:
        start = time.time()
        res, _ = run_cmd(["hacker-laws", "--help"])
        elapsed = time.time() - start
        benchmark("help_time_ms", int(elapsed * 1000))
        if res and res.returncode == 0 and "Usage" in res.stdout:
            print(f"TEST_PASS:{name}")
            return True
        else:
            print(f"TEST_FAIL:{name}:non_zero_exit_or_no_usage")
            return False
    except FileNotFoundError:
        print(f"TEST_FAIL:{name}:binary_not_found")
        return False
    except Exception as e:
        print(f"TEST_FAIL:{name}:{e}")
        return False

def test_generate_site():
    name = "generate_site"
    try:
        with tempfile.TemporaryDirectory() as outdir:
            start = time.time()
            res, _ = run_cmd(["hacker-laws", "generate", "--output", outdir])
            elapsed = time.time() - start
            benchmark("generate_time_ms", int(elapsed * 1000))
            if res and res.returncode == 0 and os.listdir(outdir):
                print(f"TEST_PASS:{name}")
                return True
            else:
                print(f"TEST_FAIL:{name}:no_output_or_error")
                return False
    except Exception as e:
        print(f"TEST_FAIL:{name}:{e}")
        return False

def baseline_mkdocs():
    # install mkdocs and measure a simple build
    try:
        subprocess.run([sys.executable, "-m", "pip", "install", "mkdocs"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        # create minimal mkdocs config
        with tempfile.TemporaryDirectory() as tmp:
            pathlib.Path(tmp, "mkdocs.yml").write_text("site_name: Test\nnav:\n  - Home: index.md\n")
            pathlib.Path(tmp, "index.md").write_text("# Hello")
            start = time.time()
            res, _ = run_cmd([sys.executable, "-m", "mkdocs", "build", "-f", "mkdocs.yml", "-d", "site"], cwd=tmp)
            elapsed = time.time() - start
            if res and res.returncode == 0:
                benchmark("baseline_mkdocs_build_ms", int(elapsed * 1000))
                return elapsed
    except Exception:
        pass
    return None

def compare_vs_baseline():
    baseline = baseline_mkdocs()
    if baseline is None:
        return
    # use previously measured generate_time_ms if exists
    # we stored it in a temp file for simplicity
    try:
        with open("last_generate_ms.txt", "r") as f:
            our_ms = int(f.read().strip())
        ratio = our_ms / (baseline * 1000)
        benchmark(f"vs_mkdocs_build_ratio", round(ratio, 3))
    except Exception:
        pass

def main():
    # 1. install required apk packages
    apk_add(['nodejs', 'npm', 'git', 'cargo', 'rust'])

    # 2. run tests
    test_install()
    test_help()
    # capture generate time for later comparison
    try:
        with tempfile.TemporaryDirectory() as outdir:
            start = time.time()
            res, _ = run_cmd(["hacker-laws", "generate", "--output", outdir])
            elapsed = time.time() - start
            ms = int(elapsed * 1000)
            benchmark("generate_time_ms", ms)
            with open("last_generate_ms.txt", "w") as f:
                f.write(str(ms))
            if res and res.returncode == 0 and os.listdir(outdir):
                print("TEST_PASS:generate_site")
            else:
                print("TEST_FAIL:generate_site:no_output")
    except Exception as e:
        print(f"TEST_FAIL:generate_site:{e}")

    compare_vs_baseline()

    # 3. final marker
    print("RUN_OK")

if __name__ == "__main__":
    main()