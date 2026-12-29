import subprocess, sys, os, time, json, tracemalloc, hashlib, shutil
from pathlib import Path

def print_marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, cwd=None):
    result = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    return result

def install_apk(pkg):
    try:
        res = subprocess.run(['apk', 'add', '--no-cache', pkg], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if res.returncode == 0:
            print_marker("INSTALL_OK")
        else:
            print_marker(f"INSTALL_FAIL:{pkg}:{res.stderr.strip()}")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{pkg}:{e}")

def benchmark(name, start, end, mem_start=None, mem_end=None):
    duration = end - start
    if name.startswith("mem_"):
        value = (mem_end - mem_start) / 1024  # KiB
        print_marker(f"BENCHMARK:{name}:{value:.2f}")
    else:
        # seconds to two decimals
        print_marker(f"BENCHMARK:{name}:{duration:.2f}")

def main():
    # 1. Install required system packages
    install_apk('git')
    install_apk('make')
    install_apk('gcc')
    install_apk('musl-dev')
    install_apk('cmake')
    install_apk('ninja')
    install_apk('python3')
    install_apk('py3-pip')
    install_apk('clang')  # may be needed

    repo_url = "https://github.com/ReBIOS-Project/ReBIOS.git"
    work_dir = Path("/tmp/rebios_test")
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True)

    # Benchmark clone time
    t0 = time.time()
    clone_res = run_cmd(['git', 'clone', '--depth', '1', repo_url, str(work_dir)])
    t1 = time.time()
    if clone_res.returncode != 0:
        print_marker(f"TEST_FAIL:clone_repo:{clone_res.stderr.strip()}")
    else:
        print_marker("TEST_PASS:clone_repo")
        benchmark("clone_time_s", t0, t1)

    # Count source files and languages
    try:
        exts = {}
        file_count = 0
        for f in work_dir.rglob("*"):
            if f.is_file():
                file_count += 1
                ext = f.suffix.lower()
                exts[ext] = exts.get(ext, 0) + 1
        print_marker(f"TEST_PASS:count_files")
        print_marker(f"BENCHMARK:file_count:{file_count}")
        for ext, cnt in exts.items():
            print_marker(f"BENCHMARK:ext_{ext}_count:{cnt}")
    except Exception as e:
        print_marker(f"TEST_FAIL:count_files:{e}")

    # Attempt to build firmware (use provided build script if exists)
    build_script = work_dir / "Makefile"
    build_success = False
    build_time = None
    if build_script.exists():
        t0 = time.time()
        try:
            res = run_cmd(['make', '-C', str(work_dir)], cwd=str(work_dir))
            t1 = time.time()
            if res.returncode == 0:
                build_success = True
                print_marker("TEST_PASS:build_firmware")
                benchmark("build_time_s", t0, t1)
                build_time = t1 - t0
            else:
                print_marker(f"TEST_FAIL:build_firmware:{res.stderr.strip()}")
        except Exception as e:
            print_marker(f"TEST_FAIL:build_firmware:{e}")
    else:
        print_marker("TEST_SKIP:build_firmware:No Makefile found")

    # Measure firmware binary size if built
    if build_success:
        # heuristically look for .bin or .rom files
        bin_files = list(work_dir.rglob("*.bin")) + list(work_dir.rglob("*.rom"))
        if bin_files:
            size = sum(f.stat().st_size for f in bin_files)
            print_marker(f"BENCHMARK:firmware_size_bytes:{size}")
        else:
            print_marker("TEST_SKIP:firmware_size:No binary output found")
    else:
        print_marker("TEST_SKIP:firmware_size:Build not successful")

    # Run any Python examples (look for .py files with __main__ guard)
    examples = list(work_dir.rglob("*.py"))
    for ex in examples:
        try:
            # simple check for __main__ guard
            text = ex.read_text()
            if "__name__ == '__main__'" in text:
                t0 = time.time()
                res = run_cmd([sys.executable, str(ex)], cwd=str(ex.parent))
                t1 = time.time()
                if res.returncode == 0:
                    print_marker(f"TEST_PASS:run_example:{ex.name}")
                    benchmark("example_run_time_s", t0, t1)
                else:
                    print_marker(f"TEST_FAIL:run_example:{ex.name}:{res.stderr.strip()}")
        except Exception as e:
            print_marker(f"TEST_FAIL:run_example:{ex.name}:{e}")

    # Baseline comparison with coreboot (approx known build time 30s)
    baseline_time = 30.0
    if build_time is not None:
        ratio = build_time / baseline_time
        print_marker(f"BENCHMARK:vs_coreboot_build_time_ratio:{ratio:.2f}")

    # Final marker
    print_marker("RUN_OK")

if __name__ == "__main__":
    main()