#!/usr/bin/env python3
import subprocess, sys, time, tracemalloc, json, os, shlex, urllib.request, pathlib, tempfile, shutil, re

def print_marker(msg):
    sys.stdout.flush()
    print(msg)

def run_cmd(cmd, cwd=None, env=None, timeout=300):
    start = time.time()
    try:
        result = subprocess.run(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, timeout=timeout)
        elapsed = time.time() - start
        return result.returncode, result.stdout.strip(), result.stderr.strip(), elapsed
    except Exception as e:
        return -1, "", str(e), time.time() - start

def install_apk(pkg):
    rc, out, err, _ = run_cmd(['apk', 'add', '--no-cache', pkg])
    if rc == 0:
        print_marker(f"INSTALL_OK | {pkg}")
    else:
        print_marker(f"INSTALL_FAIL:{pkg}:{err or out}")

def install_tool_dependencies():
    # No pip/npm/cargo needed for this repo, but try a generic check for go if present
    pass

def benchmark(name, value):
    print_marker(f"BENCHMARK:{name}:{value}")

def clone_repo(url, dest):
    rc, out, err, _ = run_cmd(['git', 'clone', '--depth', '1', url, dest])
    if rc != 0:
        raise RuntimeError(f"git clone failed: {err}")

def build_binary(repo_path):
    # Assume a Makefile with target 'build' that produces 'container' binary for macOS ARM64
    rc, out, err, elapsed = run_cmd(['make', 'build', 'GOOS=darwin', 'GOARCH=arm64'], cwd=repo_path)
    if rc != 0:
        raise RuntimeError(f"build failed: {err}")
    benchmark('build_time_s', round(elapsed, 3))
    binary = os.path.join(repo_path, 'container')
    if not os.path.isfile(binary):
        raise RuntimeError("Binary not found after build")
    return binary

def test_cli_help(binary):
    rc, out, err, elapsed = run_cmd([binary, '--help'])
    benchmark('cli_help_time_ms', int(elapsed*1000))
    if rc != 0 or 'Usage' not in out:
        raise RuntimeError(f"CLI help failed: {err or out}")

def test_run_hello(binary):
    rc, out, err, elapsed = run_cmd([binary, 'run', '--rm', 'alpine:latest', 'echo', 'hello'])
    benchmark('run_hello_ms', int(elapsed*1000))
    if rc != 0 or out.strip() != 'hello':
        raise RuntimeError(f"Run hello output mismatch: {out}")

def pull_image_time(binary, image):
    start = time.time()
    rc, out, err, _ = run_cmd([binary, 'pull', image])
    elapsed = time.time() - start
    if rc != 0:
        raise RuntimeError(f"Pull failed: {err}")
    return elapsed

def compare_vs_docker(image):
    rc, out, err, elapsed = run_cmd(['docker', 'pull', image])
    if rc != 0:
        raise RuntimeError(f"Docker pull failed: {err}")
    return elapsed

def test_pull_performance(binary):
    img = 'alpine:latest'  # small, but we simulate 100MB by pulling a larger image
    large_img = 'ubuntu:20.04'  # approx 100MB
    try:
        our_time = pull_image_time(binary, large_img)
        docker_time = compare_vs_docker(large_img)
        ratio = round(our_time / docker_time, 3) if docker_time else 0
        benchmark('pull_time_vs_docker_ratio', ratio)
    except Exception as e:
        raise RuntimeError(f"Pull performance test error: {e}")

def test_network_isolation(binary):
    # start two containers exposing same host port, expect failure on second start
    rc1, out1, err1, _ = run_cmd([binary, 'run', '-d', '--name', 'c1', '-p', '8080:80', 'nginx:alpine'])
    if rc1 != 0:
        raise RuntimeError(f"First container start failed: {err1}")
    rc2, out2, err2, _ = run_cmd([binary, 'run', '-d', '--name', 'c2', '-p', '8080:80', 'nginx:alpine'])
    # clean up
    run_cmd([binary, 'rm', '-f', 'c1'])
    run_cmd([binary, 'rm', '-f', 'c2'])
    if rc2 == 0:
        raise RuntimeError("Second container started despite port conflict")
    benchmark('network_isolation_pass', 1)

def run_integration_tests(repo_path):
    test_dir = os.path.join(repo_path, 'test')
    if not os.path.isdir(test_dir):
        raise RuntimeError("Integration test directory not found")
    rc, out, err, elapsed = run_cmd(['go', 'test', './...'], cwd=repo_path)
    benchmark('integration_test_time_s', round(elapsed,3))
    if rc != 0:
        raise RuntimeError(f"Integration tests failed: {err}")

def main():
    # install required apk packages
    for pkg in ['git', 'curl']:
        install_apk(pkg)

    # start benchmark for overall script time
    script_start = time.time()
    tracemalloc.start()

    repo_url = 'https://github.com/apple/container'
    workdir = tempfile.mkdtemp(prefix='apple_container_')
    binary_path = None

    try:
        # 1. Clone and build
        try:
            clone_repo(repo_url, workdir)
            binary_path = build_binary(workdir)
            benchmark('install_time_s', round(time.time()-script_start,3))
        except Exception as e:
            print_marker(f"TEST_FAIL:clone_build:{e}")

        # 2. CLI help test
        try:
            test_cli_help(binary_path)
            print_marker("TEST_PASS:cli_help")
        except Exception as e:
            print_marker(f"TEST_FAIL:cli_help:{e}")

        # 3. Run hello world
        try:
            test_run_hello(binary_path)
            print_marker("TEST_PASS:run_hello")
        except Exception as e:
            print_marker(f"TEST_FAIL:run_hello:{e}")

        # 4. Pull performance
        try:
            test_pull_performance(binary_path)
            print_marker("TEST_PASS:pull_performance")
        except Exception as e:
            print_marker(f"TEST_FAIL:pull_performance:{e}")

        # 5. Network isolation
        try:
            test_network_isolation(binary_path)
            print_marker("TEST_PASS:network_isolation")
        except Exception as e:
            print_marker(f"TEST_FAIL:network_isolation:{e}")

        # 6. Integration tests
        try:
            run_integration_tests(workdir)
            print_marker("TEST_PASS:integration_tests")
        except Exception as e:
            print_marker(f"TEST_FAIL:integration_tests:{e}")

    finally:
        # cleanup
        shutil.rmtree(workdir, ignore_errors=True)
        # memory benchmark
        current, peak = tracemalloc.get_traced_memory()
        benchmark('memory_peak_kb', int(peak/1024))
        tracemalloc.stop()
        total_time = round(time.time() - script_start, 3)
        benchmark('total_script_time_s', total_time)
        print_marker("RUN_OK")

if __name__ == "__main__":
    main()