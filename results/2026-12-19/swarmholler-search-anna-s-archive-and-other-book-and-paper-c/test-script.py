#!/usr/bin/env python3
import subprocess, sys, os, time, tracemalloc, shutil, json, math, pathlib, random, string, threading, queue

# Helper to print markers
def mark(msg):
    print(msg, flush=True)

def run_cmd(cmd, cwd=None, env=None, capture=False):
    try:
        result = subprocess.run(
            cmd,
            cwd=cwd,
            env=env,
            stdout=subprocess.PIPE if capture else None,
            stderr=subprocess.PIPE if capture else None,
            text=True,
            check=True,
        )
        return result.stdout if capture else ""
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"Command {' '.join(cmd)} failed: {e.stderr.strip() if e.stderr else e}")

def install_apk(packages):
    try:
        run_cmd(['apk', 'add', '--no-cache'] + packages)
        mark("INSTALL_OK")
    except Exception as e:
        mark(f"INSTALL_FAIL:{e}")

def benchmark(name, func, *args, **kwargs):
    start = time.time()
    tracemalloc.start()
    try:
        result = func(*args, **kwargs)
    finally:
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    elapsed = time.time() - start
    mark(f"BENCHMARK:{name}:{elapsed:.3f}")
    # also report memory peak in KB
    mark(f"BENCHMARK:{name}_peak_kb:{peak/1024:.1f}")
    return result

# 1. Install required system packages
install_apk(['nodejs', 'npm', 'git', 'cargo', 'rust'])

# Global paths
BASE_DIR = pathlib.Path("/tmp/swarmholler_test")
REPO_URL = "https://github.com/emberian/swarmholler.git"
REPO_DIR = BASE_DIR / "swarmholler"
SAMPLE_CSV_URL = "https://raw.githubusercontent.com/emberian/swarmholler/main/tests/sample_annas_archive.csv"
CSV_PATH = BASE_DIR / "sample.csv"
INDEX_PATH = BASE_DIR / "index.sqlite"

# Ensure clean workspace
if BASE_DIR.exists():
    shutil.rmtree(BASE_DIR)
BASE_DIR.mkdir(parents=True)

# Test 1: Clone and build with cargo
def test_clone_build():
    benchmark("clone_time_s", lambda: run_cmd(['git', 'clone', '--depth', '1', REPO_URL, str(REPO_DIR)]))
    # Build
    benchmark("cargo_build_s", lambda: run_cmd(['cargo', 'build', '--release'], cwd=REPO_DIR))
    # Verify binary exists
    binary = REPO_DIR / "target" / "release" / "swarmholler"
    if not binary.is_file():
        raise FileNotFoundError("Built binary not found")
    return binary

try:
    binary_path = test_clone_build()
    mark("TEST_PASS:test_clone_build")
except Exception as e:
    mark(f"TEST_FAIL:test_clone_build:{e}")

# Test 2: Download sample CSV and index it
def test_index():
    # download csv
    benchmark("download_csv_s", lambda: run_cmd(['wget', '-O', str(CSV_PATH), SAMPLE_CSV_URL]))
    # run index
    benchmark("index_time_s", lambda: run_cmd([str(binary_path), "index", str(CSV_PATH), str(INDEX_PATH)]))
    if not INDEX_PATH.is_file():
        raise FileNotFoundError("Index file not created")
    # simple size check
    size_kb = INDEX_PATH.stat().st_size / 1024
    mark(f"BENCHMARK:index_size_kb:{size_kb:.1f}")

try:
    test_index()
    mark("TEST_PASS:test_index")
except Exception as e:
    mark(f"TEST_FAIL:test_index:{e}")

# Test 3: Basic search query
def test_search():
    # Perform a search that should match something in sample csv
    out = benchmark("search_query_s", lambda: run_cmd([str(binary_path), "search", "quantum", str(INDEX_PATH)], capture=True))
    # Expect JSON output; parse and ensure at least one hit
    try:
        data = json.loads(out)
        if not isinstance(data, list) or len(data) == 0:
            raise ValueError("No results returned")
    except json.JSONDecodeError:
        raise ValueError("Search output not valid JSON")
    return out

try:
    test_search()
    mark("TEST_PASS:test_search")
except Exception as e:
    mark(f"TEST_FAIL:test_search:{e}")

# Test 4: Benchmark search latency vs ripgrep
def bench_search_latency():
    # generate dummy queries (random words from sample file)
    with open(CSV_PATH, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    words = set()
    for line in lines[:1000]:
        words.update(line.split())
    queries = random.sample(list(words), min(100, len(words)))

    # Swarmholler latency
    def run_swarm():
        total = 0.0
        for q in queries:
            t0 = time.time()
            run_cmd([str(binary_path), "search", q, str(INDEX_PATH)], capture=True)
            total += time.time() - t0
        return total / len(queries)

    swarm_avg = benchmark("swarmholler_latency_s", run_swarm)

    # Ripgrep latency on same CSV (as plain text search)
    def run_rg():
        total = 0.0
        for q in queries:
            t0 = time.time()
            run_cmd(['rg', q, str(CSV_PATH)], capture=True)
            total += time.time() - t0
        return total / len(queries)

    try:
        rg_avg = benchmark("ripgrep_latency_s", run_rg)
        ratio = swarm_avg / rg_avg if rg_avg > 0 else math.inf
        mark(f"BENCHMARK:vs_ripgrep_latency_ratio:{ratio:.3f}")
    except Exception as e:
        mark(f"TEST_SKIP:vs_ripgrep_latency:{e}")

try:
    bench_search_latency()
    mark("TEST_PASS:test_search_latency")
except Exception as e:
    mark(f"TEST_FAIL:test_search_latency:{e}")

# Test 5: Help output
def test_help():
    out = benchmark("help_output_s", lambda: run_cmd([str(binary_path), "--help"], capture=True))
    if "Usage" not in out and "swarmholler" not in out:
        raise ValueError("Help output does not contain expected keywords")
    return out

try:
    test_help()
    mark("TEST_PASS:test_help")
except Exception as e:
    mark(f"TEST_FAIL:test_help:{e}")

# Final marker
mark("RUN_OK")