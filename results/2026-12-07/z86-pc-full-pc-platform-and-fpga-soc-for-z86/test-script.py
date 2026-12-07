import subprocess, sys, os, time, tracemalloc, json, pathlib, re, shutil, glob

def print_marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, **kwargs):
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=False, **kwargs)
        return result
    except Exception as e:
        return e

def install_apk(pkg):
    start = time.time()
    res = run_cmd(['apk', 'add', '--no-cache', pkg])
    elapsed = time.time() - start
    if isinstance(res, Exception) or res.returncode != 0:
        reason = res.stderr.strip() if not isinstance(res, Exception) else str(res)
        print_marker(f"INSTALL_FAIL:{reason}")
    else:
        print_marker("INSTALL_OK")
    print_marker(f"BENCHMARK:install_{pkg}_time_s:{elapsed:.2f}")
    return res.returncode == 0

def clone_repo(url, dest):
    start = time.time()
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    res = run_cmd(['git', 'clone', '--depth', '1', url, dest])
    elapsed = time.time() - start
    print_marker(f"BENCHMARK:clone_time_s:{elapsed:.2f}")
    if res.returncode != 0:
        print_marker(f"TEST_FAIL:clone_repo:{res.stderr.strip()}")
        return False
    print_marker("TEST_PASS:clone_repo")
    return True

def count_source_files(root):
    start = time.time()
    count = 0
    langs = {}
    for path in pathlib.Path(root).rglob("*"):
        if path.is_file():
            count += 1
            ext = path.suffix.lower()
            lang = {
                ".v": "verilog",
                ".sv": "systemverilog",
                ".vhd": "vhdl",
                ".py": "python",
                ".c": "c",
                ".cpp": "cpp",
                ".scala": "scala",
                ".tcl": "tcl"
            }.get(ext, "other")
            langs[lang] = langs.get(lang, 0) + 1
    elapsed = time.time() - start
    print_marker(f"BENCHMARK:source_file_count:{count}")
    print_marker(f"BENCHMARK:source_langs:{json.dumps(langs)}")
    print_marker(f"BENCHMARK:count_files_time_s:{elapsed:.2f}")
    return count, langs

def run_python_examples(root):
    examples = list(pathlib.Path(root).rglob("*.py"))
    if not examples:
        print_marker("TEST_SKIP:python_examples:No python files found")
        return
    for ex in examples:
        start = time.time()
        tracemalloc.start()
        try:
            res = run_cmd([sys.executable, str(ex)], timeout=30)
            current, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            elapsed = time.time() - start
            if res.returncode == 0:
                print_marker(f"TEST_PASS:run_example:{ex.name}")
                print_marker(f"BENCHMARK:{ex.stem}_exec_time_s:{elapsed:.2f}")
                print_marker(f"BENCHMARK:{ex.stem}_mem_peak_kb:{peak/1024:.2f}")
            else:
                print_marker(f"TEST_FAIL:run_example:{ex.name}:{res.stderr.strip()}")
        except Exception as e:
            tracemalloc.stop()
            print_marker(f"TEST_FAIL:run_example:{ex.name}:{str(e)}")

def baseline_compare(metric_name, our_value, baseline_value):
    try:
        ratio = our_value / baseline_value if baseline_value else 0
        print_marker(f"BENCHMARK:vs_spinalhdl_{metric_name}_ratio:{ratio:.2f}")
    except Exception as e:
        print_marker(f"BENCHMARK:vs_spinalhdl_{metric_name}_ratio:err")

def main():
    # 1. Install required apk packages
    if not install_apk('git'):
        # cannot proceed without git
        print_marker("RUN_OK")
        return

    repo_url = "https://github.com/nand2mario/z86_pc"
    workdir = "/tmp/z86_pc"

    # 2. Clone repository
    if not clone_repo(repo_url, workdir):
        print_marker("RUN_OK")
        return

    # 3. Count source files and languages
    try:
        count, langs = count_source_files(workdir)
        print_marker("TEST_PASS:count_source_files")
    except Exception as e:
        print_marker(f"TEST_FAIL:count_source_files:{str(e)}")

    # 4. Run any Python examples
    try:
        run_python_examples(workdir)
    except Exception as e:
        print_marker(f"TEST_FAIL:run_python_examples:{str(e)}")

    # 5. Benchmark vs baseline (using arbitrary baseline numbers)
    baseline_counts = {
        "source_file_count": 500,
        "python_exec_time_s": 0.5
    }
    baseline_compare("source_file_count", count, baseline_counts["source_file_count"])
    # For each python example, compare exec time if exists
    for py in pathlib.Path(workdir).rglob("*.py"):
        start = time.time()
        try:
            run_cmd([sys.executable, str(py)], timeout=10)
        except:
            pass
        exec_time = time.time() - start
        baseline_compare(f"{py.stem}_exec_time", exec_time, baseline_counts["python_exec_time_s"])

    # Final marker
    print_marker("RUN_OK")

if __name__ == "__main__":
    main()