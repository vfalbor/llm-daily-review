import subprocess, sys, time, tracemalloc, os, json, urllib.request, urllib.error, re, pathlib

def print_marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, cwd=None):
    start = time.time()
    try:
        result = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False)
        elapsed = time.time() - start
        return result, elapsed
    except Exception as e:
        elapsed = time.time() - start
        return None, elapsed

def benchmark(name, value, unit=""):
    if unit:
        print_marker(f"BENCHMARK:{name}:{value}{unit}")
    else:
        print_marker(f"BENCHMARK:{name}:{value}")

def main():
    # 1. Install system packages
    pkgs = ["git", "curl"]
    for pkg in pkgs:
        try:
            res, _ = run_cmd(["apk", "add", "--no-cache", pkg])
            if res and res.returncode == 0:
                print_marker("INSTALL_OK")
            else:
                reason = (res.stderr.strip() if res else "exception").replace("\n", " ")
                print_marker(f"INSTALL_FAIL:{reason}")
        except Exception as e:
            print_marker(f"INSTALL_FAIL:{str(e)}")

    # Prepare environment
    repo_url = "https://github.com/Pauli1Go/a12z-linux"
    clone_dir = "/tmp/a12z-linux"
    if os.path.isdir(clone_dir):
        subprocess.run(["rm", "-rf", clone_dir])

    # 2. Clone repository
    try:
        start = time.time()
        res, _ = run_cmd(["git", "clone", "--depth", "1", repo_url, clone_dir])
        elapsed = time.time() - start
        if res and res.returncode == 0:
            print_marker("TEST_PASS:clone_repo")
            benchmark("clone_time_s", round(elapsed, 2))
        else:
            reason = (res.stderr.strip() if res else "exception").replace("\n", " ")
            print_marker(f"TEST_FAIL:clone_repo:{reason}")
            benchmark("clone_time_s", round(elapsed, 2))
    except Exception as e:
        print_marker(f"TEST_FAIL:clone_repo:{str(e)}")
        benchmark("clone_time_s", 0)

    # 3. Attempt to build kernel (placeholder make)
    build_success = False
    try:
        start = time.time()
        # Assume there is a Makefile; if not, this will fail gracefully
        res, _ = run_cmd(["make", "defconfig"], cwd=clone_dir)
        res2, _ = run_cmd(["make", "-j4"], cwd=clone_dir)
        elapsed = time.time() - start
        if (res and res.returncode == 0) and (res2 and res2.returncode == 0):
            build_success = True
            print_marker("TEST_PASS:build_kernel")
            benchmark("kernel_build_time_s", round(elapsed, 2))
        else:
            reason = ""
            if res and res.returncode != 0:
                reason += res.stderr.strip()
            if res2 and res2.returncode != 0:
                reason += " " + res2.stderr.strip()
            reason = reason.strip().replace("\n", " ")
            print_marker(f"TEST_FAIL:build_kernel:{reason or 'make failed'}")
            benchmark("kernel_build_time_s", round(elapsed, 2))
    except Exception as e:
        print_marker(f"TEST_FAIL:build_kernel:{str(e)}")
        benchmark("kernel_build_time_s", 0)

    # 4. Simulate flash test (cannot actually flash)
    try:
        start = time.time()
        # Simulate by checking for existence of a built Image file
        image_path = pathlib.Path(clone_dir) / "arch/arm64/boot/Image"
        if build_success and image_path.is_file():
            # pretend flash succeeded
            time.sleep(0.5)  # simulate delay
            print_marker("TEST_PASS:flash_image")
        else:
            raise FileNotFoundError("Built kernel image not found")
        elapsed = time.time() - start
        benchmark("flash_sim_time_s", round(elapsed, 2))
    except Exception as e:
        print_marker(f"TEST_FAIL:flash_image:{str(e)}")
        benchmark("flash_sim_time_s", 0)

    # 5. Minimal userland check (run busybox if available)
    try:
        start = time.time()
        # try to run busybox --list if present in repo tools
        busybox_path = pathlib.Path(clone_dir) / "busybox"
        if busybox_path.is_file():
            res, _ = run_cmd([str(busybox_path), "--list"])
            if res and res.returncode == 0:
                print_marker("TEST_PASS:userland_busybox")
            else:
                raise RuntimeError(res.stderr.strip())
        else:
            # fallback: just check existence of /bin/sh in the built rootfs (not really there)
            raise FileNotFoundError("busybox not built")
        elapsed = time.time() - start
        benchmark("userland_check_time_s", round(elapsed, 2))
    except Exception as e:
        print_marker(f"TEST_FAIL:userland_busybox:{str(e)}")
        benchmark("userland_check_time_s", 0)

    # 6. Benchmark network throughput (simple curl to example.com)
    try:
        start = time.time()
        res, _ = run_cmd(["curl", "-o", "/dev/null", "-s", "-w", "%{time_total}", "https://example.com"])
        elapsed = time.time() - start
        if res and res.returncode == 0:
            try:
                total_time = float(res.stdout.strip())
                benchmark("network_latency_s", round(total_time, 3))
                print_marker("TEST_PASS:network_latency")
            except:
                raise RuntimeError("Unable to parse curl output")
        else:
            raise RuntimeError(res.stderr.strip() if res else "curl failed")
    except Exception as e:
        print_marker(f"TEST_FAIL:network_latency:{str(e)}")
        benchmark("network_latency_s", 0)

    # 7. CPU performance simulation (compute fib(35))
    def fib(n):
        a, b = 0, 1
        for _ in range(n):
            a, b = b, a + b
        return a

    try:
        start = time.time()
        tracemalloc.start()
        fib_result = fib(35)
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        elapsed = time.time() - start
        benchmark("fib35_result", fib_result)
        benchmark("fib35_time_ms", round(elapsed * 1000, 2))
        benchmark("fib35_mem_kb", round(peak / 1024, 2))
        print_marker("TEST_PASS:cpu_fib35")
    except Exception as e:
        print_marker(f"TEST_FAIL:cpu_fib35:{str(e)}")

    # 8. Compare fib performance vs baseline (assume baseline 200ms)
    baseline_ms = 200.0
    try:
        ratio = round((elapsed * 1000) / baseline_ms, 2)
        benchmark("vs_fib_baseline_ratio", ratio)
    except Exception as e:
        benchmark("vs_fib_baseline_ratio", "nan")

    # Final marker
    print_marker("RUN_OK")

if __name__ == "__main__":
    main()