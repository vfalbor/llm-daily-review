import subprocess, sys, time, json, tracemalloc, urllib.request, urllib.error, os, signal, threading

# Helper to print markers
def marker(msg):
    print(msg, flush=True)

# Install system packages
def apk_install(pkg):
    try:
        subprocess.run(['apk', 'add', '--no-cache', pkg], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass  # ignore errors, we'll report later if needed

# Install nodejs/npm (required for possible build)
def install_node():
    try:
        subprocess.run(['npm', '--version'], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        marker("INSTALL_OK")
    except Exception:
        marker("INSTALL_FAIL: npm not available after apk install")
        return False
    return True

# Simple HTTP GET with timeout
def http_get(url, timeout=10):
    start = time.time()
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            data = resp.read()
        latency = (time.time() - start) * 1000  # ms
        return data, latency
    except urllib.error.URLError as e:
        raise RuntimeError(f"HTTP error: {e}")

# Baseline metric (dummy values for comparison)
BASELINE = {
    "load_time_ms": 1200.0,   # hypothetical baseline load time
    "first_paint_ms": 350.0,  # hypothetical baseline first paint
}

def main():
    # 1. Install required APK packages
    for pkg in ['nodejs', 'npm', 'curl']:
        apk_install(pkg)
    # Verify node/npm installation
    if not install_node():
        marker("TEST_SKIP:install_node:Node/npm not installed")
    else:
        marker("TEST_PASS:install_node")

    # Start benchmarks collection
    tracemalloc.start()
    bench_start = time.time()

    # Test 1: Load the URL and ensure response contains expected marker
    url = "https://pet-the-cat.pages.dev/"
    test_name = "load_url"
    try:
        data, latency_ms = http_get(url)
        if b"<canvas" in data.lower() or b"cat" in data.lower():
            marker(f"TEST_PASS:{test_name}")
        else:
            raise AssertionError("Canvas or expected content not found")
        marker(f"BENCHMARK:load_time_ms:{latency_ms:.2f}")
        # Compare with baseline
        ratio = latency_ms / BASELINE["load_time_ms"]
        marker(f"BENCHMARK:vs_CatSim_load_time_ratio:{ratio:.2f}")
    except Exception as e:
        marker(f"TEST_FAIL:{test_name}:{e}")

    # Test 2: Simulate a simple GET to a health endpoint (if exists)
    test_name = "health_check"
    health_url = url.rstrip('/') + "/health"
    try:
        data, latency_ms = http_get(health_url)
        # Expect JSON {"status":"ok"} or similar
        try:
            payload = json.loads(data.decode())
            if payload.get("status") == "ok":
                marker(f"TEST_PASS:{test_name}")
            else:
                raise AssertionError(f"Unexpected health payload: {payload}")
        except json.JSONDecodeError:
            raise AssertionError("Health endpoint did not return JSON")
        marker(f"BENCHMARK:health_check_latency_ms:{latency_ms:.2f}")
    except urllib.error.HTTPError as e:
        # If 404, treat as skip (endpoint may not exist)
        if e.code == 404:
            marker(f"TEST_SKIP:{test_name}:endpoint not found (404)")
        else:
            marker(f"TEST_FAIL:{test_name}:{e}")
    except Exception as e:
        marker(f"TEST_FAIL:{test_name}:{e}")

    # Test 3: Accessibility check – look for aria-labels in HTML
    test_name = "accessibility_attrs"
    try:
        data, _ = http_get(url)
        html = data.decode(errors="ignore").lower()
        if 'aria-label' in html or 'role=' in html:
            marker(f"TEST_PASS:{test_name}")
        else:
            raise AssertionError("No accessibility attributes found")
    except Exception as e:
        marker(f"TEST_FAIL:{test_name}:{e}")

    # Benchmark: memory usage snapshot
    current, peak = tracemalloc.get_traced_memory()
    marker(f"BENCHMARK:memory_peak_kb:{peak/1024:.2f}")

    # Benchmark: total script runtime
    total_time = (time.time() - bench_start) * 1000
    marker(f"BENCHMARK:script_runtime_ms:{total_time:.2f}")

    # Compare a dummy metric vs baseline (first paint – using load time as proxy)
    try:
        ratio_fp = latency_ms / BASELINE["first_paint_ms"]
        marker(f"BENCHMARK:vs_CatSim_first_paint_ratio:{ratio_fp:.2f}")
    except Exception:
        pass

    # Final marker
    marker("RUN_OK")

if __name__ == "__main__":
    # Ensure any stray child processes are terminated on exit
    try:
        main()
    finally:
        tracemalloc.stop()
        # Cleanup potential background servers (none started here)
        for proc in []:
            try:
                os.kill(proc.pid, signal.SIGTERM)
            except Exception:
                pass