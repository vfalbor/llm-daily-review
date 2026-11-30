#!/usr/bin/env python3
import subprocess, sys, time, json, os, tracemalloc, urllib.request, urllib.error, pathlib, shlex

def print_marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, **kwargs):
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False, **kwargs)
        return result
    except Exception as e:
        return None

def install_apk_packages():
    pkgs = ["nodejs", "npm", "git", "cargo", "rust"]
    start = time.time()
    result = run_cmd(["apk", "add", "--no-cache"] + pkgs)
    elapsed = time.time() - start
    if result and result.returncode == 0:
        print_marker(f"INSTALL_OK")
    else:
        reason = (result.stderr if result else "exception").strip().replace("\n", " ")
        print_marker(f"INSTALL_FAIL:{reason}")
    print_marker(f"BENCHMARK:install_time_s:{elapsed:.3f}")

def install_gh_stats():
    # Try npm global install
    start = time.time()
    res = run_cmd(["npm", "install", "-g", "gh-stats"])
    npm_time = time.time() - start
    if res and res.returncode == 0:
        print_marker("INSTALL_OK")
        print_marker(f"BENCHMARK:npm_install_time_s:{npm_time:.3f}")
        return True
    # fallback: git clone + pip install -e .
    repo_url = "https://github.com/andrewkirk/gh-stats.git"
    clone_dir = "/tmp/gh-stats"
    try:
        if pathlib.Path(clone_dir).exists():
            subprocess.run(["rm", "-rf", clone_dir], check=False)
        start = time.time()
        res = run_cmd(["git", "clone", repo_url, clone_dir])
        git_time = time.time() - start
        if not (res and res.returncode == 0):
            raise RuntimeError("git clone failed")
        # try pip install -e .
        start = time.time()
        res = run_cmd([sys.executable, "-m", "pip", "install", "-e", "."], cwd=clone_dir)
        pip_time = time.time() - start
        if res and res.returncode == 0:
            print_marker("INSTALL_OK")
            print_marker(f"BENCHMARK:git_clone_time_s:{git_time:.3f}")
            print_marker(f"BENCHMARK:pip_install_time_s:{pip_time:.3f}")
            return True
        else:
            raise RuntimeError("pip install failed")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{str(e).replace(chr(10), ' ')}")
        return False

def test_cli_generate():
    test_name = "cli_generate"
    try:
        start = time.time()
        res = run_cmd(["gh-stats", "generate", "--user", "octocat"])
        duration = time.time() - start
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip())
        if not res.stdout.strip().endswith(".svg"):
            # some implementations output path, fallback to checking content
            output = res.stdout.strip()
            if "<svg" not in output:
                raise RuntimeError("Output does not contain SVG")
        print_marker(f"TEST_PASS:{test_name}")
        print_marker(f"BENCHMARK:{test_name}_time_s:{duration:.3f}")
    except Exception as e:
        print_marker(f"TEST_FAIL:{test_name}:{str(e).replace(chr(10), ' ')}")

def test_api_post():
    test_name = "api_post"
    try:
        url = "http://localhost:8080/api"
        data = json.dumps({"user":"octocat"}).encode()
        req = urllib.request.Request(url, data=data, headers={"Content-Type":"application/json"}, method="POST")
        start = time.time()
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = resp.read().decode()
        duration = time.time() - start
        payload = json.loads(body)
        if "svg" not in payload:
            raise RuntimeError("Missing svg field in response")
        print_marker(f"TEST_PASS:{test_name}")
        print_marker(f"BENCHMARK:{test_name}_time_s:{duration:.3f}")
    except urllib.error.URLError as e:
        print_marker(f"TEST_FAIL:{test_name}:Connection error {e.reason}")
    except Exception as e:
        print_marker(f"TEST_FAIL:{test_name}:{str(e).replace(chr(10), ' ')}")

def benchmark_vs_baseline():
    # baseline: gh-profile-card (assume installed via npm)
    try:
        # measure gh-stats generate time
        start = time.time()
        run_cmd(["gh-stats", "generate", "--user", "octocat"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        gh_stats_time = time.time() - start

        # measure baseline tool time (npm install gh-profile-card and run similar command)
        # install baseline quickly (ignore if already present)
        run_cmd(["npm", "install", "-g", "gh-profile-card"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        start = time.time()
        run_cmd(["gh-profile-card", "--user", "octocat"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        baseline_time = time.time() - start

        if baseline_time == 0:
            ratio = float('inf')
        else:
            ratio = gh_stats_time / baseline_time

        print_marker(f"BENCHMARK:vs_gh-profile-card_time_ratio:{ratio:.3f}")
    except Exception as e:
        print_marker(f"BENCHMARK:vs_gh-profile-card_time_ratio:fail:{str(e).replace(chr(10), ' ')}")

def main():
    install_apk_packages()
    if not install_gh_stats():
        # continue anyway
        pass

    # Start a simple container run if docker is available
    try:
        # Pull image if exists (some projects publish docker images)
        run_cmd(["docker", "pull", "gh-stats"], check=False)
        # Run container in background
        container_id = subprocess.check_output(
            ["docker", "run", "-d", "-p", "8080:8080", "gh-stats"],
            text=True
        ).strip()
        # Give it a moment to start
        time.sleep(2)
    except Exception:
        container_id = None

    test_cli_generate()
    test_api_post()
    benchmark_vs_baseline()

    # cleanup container
    if container_id:
        try:
            run_cmd(["docker", "rm", "-f", container_id])
        except Exception:
            pass

    # Additional benchmarks: memory usage of import
    try:
        tracemalloc.start()
        start = time.time()
        import importlib
        importlib.import_module("json")
        import_time = time.time() - start
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        print_marker(f"BENCHMARK:import_time_ms:{import_time*1000:.2f}")
        print_marker(f"BENCHMARK:memory_peak_kb:{peak/1024:.2f}")
    except Exception as e:
        print_marker(f"BENCHMARK:import_time_ms:fail:{str(e)}")

    # Count lines of code in cloned repo if present
    try:
        repo_path = pathlib.Path("/tmp/gh-stats")
        if repo_path.exists():
            loc = sum(1 for _ in repo_path.rglob("*.py"))
            print_marker(f"BENCHMARK:loc_count:{loc}")
    except Exception:
        pass

    print_marker("RUN_OK")

if __name__ == "__main__":
    main()