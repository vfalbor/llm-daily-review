import subprocess, sys, time, tracemalloc, json, os, shlex, traceback

def print_marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, **kwargs):
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **kwargs)
        return result
    except Exception as e:
        return None

def install_apk(pkg):
    res = run_cmd(['apk', 'add', '--no-cache', pkg], check=False)
    if res and res.returncode == 0:
        print_marker("INSTALL_OK")
    else:
        reason = (res.stderr.strip() if res else str(e))
        print_marker(f"INSTALL_FAIL:{reason}")

def pip_install(package):
    start = time.time()
    res = run_cmd([sys.executable, '-m', 'pip', 'install', '--quiet', package])
    elapsed = time.time() - start
    if res and res.returncode == 0:
        print_marker("INSTALL_OK")
        print_marker(f"BENCHMARK:install_time_s:{elapsed:.3f}")
        return True
    else:
        reason = (res.stderr.strip() if res else "unknown")
        print_marker(f"INSTALL_FAIL:{reason}")
        print_marker(f"BENCHMARK:install_time_s:{elapsed:.3f}")
        return False

def pip_install_editable(path):
    start = time.time()
    res = run_cmd([sys.executable, '-m', 'pip', 'install', '-e', path])
    elapsed = time.time() - start
    if res and res.returncode == 0:
        print_marker("INSTALL_OK")
        print_marker(f"BENCHMARK:install_editable_time_s:{elapsed:.3f}")
        return True
    else:
        reason = (res.stderr.strip() if res else "unknown")
        print_marker(f"INSTALL_FAIL:{reason}")
        print_marker(f"BENCHMARK:install_editable_time_s:{elapsed:.3f}")
        return False

def measure_import():
    start = time.time()
    tracemalloc.start()
    try:
        import hn_undocumented
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        elapsed_ms = (time.time() - start) * 1000
        print_marker(f"BENCHMARK:import_time_ms:{elapsed_ms:.2f}")
        print_marker(f"BENCHMARK:import_memory_kb:{peak/1024:.2f}")
        return True
    except Exception as e:
        tracemalloc.stop()
        print_marker(f"TEST_FAIL:import_module:{e}")
        return False

def test_cli_list_features():
    try:
        start = time.time()
        res = run_cmd(['hn-undocumented', '--list-features'])
        elapsed = (time.time() - start) * 1000
        if res and res.returncode == 0:
            if "search" in res.stdout.lower() or "metadata" in res.stdout.lower():
                print_marker("TEST_PASS:cli_list_features")
            else:
                print_marker("TEST_FAIL:cli_list_features:expected feature not found")
        else:
            print_marker(f"TEST_FAIL:cli_list_features:{res.stderr.strip() if res else 'no output'}")
        print_marker(f"BENCHMARK:cli_list_features_ms:{elapsed:.2f}")
    except Exception as e:
        print_marker(f"TEST_FAIL:cli_list_features:{e}")

def test_fetch_top_story():
    try:
        import hn_undocumented as hnu
        start = time.time()
        story = hnu.get_item(1)  # known top story id
        elapsed = (time.time() - start) * 1000
        if isinstance(story, dict) and story.get("id") == 1:
            print_marker("TEST_PASS:fetch_top_story")
        else:
            print_marker("TEST_FAIL:fetch_top_story:invalid response")
        print_marker(f"BENCHMARK:fetch_top_story_ms:{elapsed:.2f}")
    except Exception as e:
        print_marker(f"TEST_FAIL:fetch_top_story:{e}")

def test_batch_requests():
    try:
        import hn_undocumented as hnu
        ids = list(range(1, 101))
        start = time.time()
        for i in ids:
            hnu.get_item(i)
        elapsed = (time.time() - start) * 1000
        print_marker("TEST_PASS:batch_requests")
        print_marker(f"BENCHMARK:batch_100_requests_ms:{elapsed:.2f}")
    except Exception as e:
        print_marker(f"TEST_FAIL:batch_requests:{e}")

def compare_vs_baseline():
    # baseline: hnapi (assumed installed)
    try:
        import hnapi
        start = time.time()
        hnapi.item(1)
        baseline_elapsed = (time.time() - start) * 1000
    except Exception:
        baseline_elapsed = None

    try:
        import hn_undocumented as hnu
        start = time.time()
        hnu.get_item(1)
        our_elapsed = (time.time() - start) * 1000
    except Exception:
        our_elapsed = None

    if baseline_elapsed and our_elapsed:
        ratio = our_elapsed / baseline_elapsed
        print_marker(f"BENCHMARK:vs_hnapi_latency_ratio:{ratio:.3f}")
    else:
        print_marker("BENCHMARK:vs_hnapi_latency_ratio:NA")

def main():
    # 1. install apk packages
    install_apk('git')
    install_apk('python3-dev')  # may help compilation

    # 2. install package via pip
    installed = pip_install('minimaxir/hacker-news-undocumented')
    if not installed:
        # fallback to git clone + editable install
        clone_dir = '/tmp/hn_undoc'
        res = run_cmd(['git', 'clone', 'https://github.com/minimaxir/hacker-news-undocumented.git', clone_dir])
        if res and res.returncode == 0:
            pip_install_editable(clone_dir)
        else:
            print_marker("TEST_SKIP:clone_repo:git clone failed")

    # 3. run tests
    try:
        if measure_import():
            test_cli_list_features()
            test_fetch_top_story()
            test_batch_requests()
    except Exception as e:
        print_marker(f"TEST_FAIL:overall:{e}")

    # 4. benchmarks vs baseline
    compare_vs_baseline()

    # ensure at least 3 benchmark lines (install, import, one test)
    # already printed above

    print_marker("RUN_OK")

if __name__ == "__main__":
    main()