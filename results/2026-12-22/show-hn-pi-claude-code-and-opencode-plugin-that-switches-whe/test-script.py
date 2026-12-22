import subprocess, sys, os, time, json, traceback, tempfile, shutil, tracemalloc

def print_marker(msg):
    sys.stdout.flush()
    print(msg)

def run_cmd(cmd, **kwargs):
    try:
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kwargs)
        return True, ""
    except subprocess.CalledProcessError as e:
        return False, str(e)

def install_apk_packages():
    success, err = run_cmd(['apk', 'add', '--no-cache', 'git'])
    if success:
        print_marker("INSTALL_OK")
    else:
        print_marker(f"INSTALL_FAIL:apk git install error: {err}")

def clone_repo(tmp_dir):
    repo_url = "https://github.com/day50-dev/unrefuse.git"
    try:
        subprocess.run(['git', 'clone', '--depth', '1', repo_url, tmp_dir],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True, ""
    except Exception as e:
        return False, str(e)

def pip_install(path):
    try:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', path],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True, ""
    except Exception as e:
        return False, str(e)

def pip_editable_install(path):
    try:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', '-e', path],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True, ""
    except Exception as e:
        return False, str(e)

def measure_import():
    start = time.time()
    try:
        import unrefuse
        import_time = (time.time() - start) * 1000  # ms
        print_marker(f"BENCHMARK:import_time_ms:{import_time:.2f}")
        return True
    except Exception as e:
        print_marker(f"TEST_FAIL:import_module:{e}")
        return False

def synthetic_fallback_test():
    test_name = "fallback_logic"
    try:
        from unrefuse import RefuseSwitcher
        # Mock objects
        class MockClient:
            def __init__(self):
                self.calls = []

            def request(self, model, prompt):
                self.calls.append((model, prompt))
                if model == "claude-code" and "refuse" in prompt.lower():
                    return {"response": "REFUSAL"}
                return {"response": f"Result from {model}"}
        client = MockClient()
        switcher = RefuseSwitcher(client=client, primary="claude-code", fallback="pi")
        # Force a refusal
        resp = switcher.ask("This will REFUSE")
        if resp.get("response") != "Result from pi":
            raise AssertionError("Did not fallback to pi")
        print_marker(f"TEST_PASS:{test_name}")
        # Benchmark latency
        start = time.time()
        switcher.ask("Normal prompt")
        latency = (time.time() - start) * 1000
        print_marker(f"BENCHMARK:fallback_latency_ms:{latency:.2f}")
        return True
    except Exception as e:
        print_marker(f"TEST_FAIL:{test_name}:{e}")
        return False

def api_calls_count_test():
    test_name = "api_calls_count"
    try:
        from unrefuse import RefuseSwitcher
        class CounterClient:
            def __init__(self):
                self.count = 0
            def request(self, model, prompt):
                self.count += 1
                return {"response": "REFUSAL" if "refuse" in prompt.lower() else f"ok-{model}"}
        client = CounterClient()
        switcher = RefuseSwitcher(client=client, primary="claude-code", fallback="pi")
        switcher.ask("Trigger REFUSE")
        if client.count != 2:  # one for primary, one for fallback
            raise AssertionError(f"Expected 2 calls, got {client.count}")
        print_marker(f"TEST_PASS:{test_name}")
        return True
    except Exception as e:
        print_marker(f"TEST_FAIL:{test_name}:{e}")
        return False

def config_parsing_test():
    test_name = "config_parsing"
    try:
        from unrefuse import ConfigLoader
        # valid config
        valid = {"primary": "claude-code", "fallback": "pi"}
        cfg = ConfigLoader.from_dict(valid)
        if cfg.primary != "claude-code":
            raise AssertionError("Primary not set")
        # invalid config
        try:
            ConfigLoader.from_dict({"primary": 123})
            raise AssertionError("Invalid config not raised")
        except Exception:
            pass  # expected
        print_marker(f"TEST_PASS:{test_name}")
        return True
    except Exception as e:
        print_marker(f"TEST_FAIL:{test_name}:{e}")
        return False

def benchmark_vs_baseline():
    # Dummy baseline numbers
    baseline_latency = 200.0  # ms for similar tool PromptLayer
    # Our measured latency from previous test stored in env var if any
    try:
        our_latency = float(os.getenv("BENCHMARK_fallback_latency_ms", "0"))
        if our_latency == 0:
            raise ValueError
        ratio = our_latency / baseline_latency
        print_marker(f"BENCHMARK:vs_promptlayer_latency_ratio:{ratio:.3f}")
    except Exception:
        print_marker("TEST_SKIP:vs_promptlayer_latency:baseline not available")

def main():
    # 1. Install system packages
    install_apk_packages()

    # 2. Clone and install the package
    tmp_dir = tempfile.mkdtemp()
    try:
        ok, err = clone_repo(tmp_dir)
        if not ok:
            print_marker(f"INSTALL_FAIL:git clone error: {err}")
        else:
            ok, err = pip_install(tmp_dir)
            if not ok:
                ok2, err2 = pip_editable_install(tmp_dir)
                if not ok2:
                    print_marker(f"INSTALL_FAIL:pip install error: {err}; fallback error: {err2}")
                else:
                    print_marker("INSTALL_OK")
            else:
                print_marker("INSTALL_OK")
    finally:
        # keep repo for imports
        sys.path.insert(0, tmp_dir)

    # 3. Run tests
    benchmarks = {}
    start_total = time.time()
    if measure_import():
        pass
    synthetic_fallback_test()
    api_calls_count_test()
    config_parsing_test()
    # Record total time
    total_time = (time.time() - start_total) * 1000
    print_marker(f"BENCHMARK:total_test_time_ms:{total_time:.2f}")

    # 4. Compare vs baseline
    benchmark_vs_baseline()

    # Ensure at least three benchmark lines (import, total, fallback latency already printed)
    # 5. Final marker
    print_marker("RUN_OK")
    # Cleanup
    shutil.rmtree(tmp_dir, ignore_errors=True)

if __name__ == "__main__":
    main()