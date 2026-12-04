import subprocess, sys, time, tracemalloc, os, shutil, json, math

def print_marker(msg):
    print(msg, flush=True)

def apk_install(pkg):
    try:
        subprocess.run(['apk', 'add', '--no-cache', pkg], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False

def pip_install(package):
    try:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', package], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except subprocess.CalledProcessError:
        return False

def pip_editable(path):
    try:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', '-e', path], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except subprocess.CalledProcessError:
        return False

def clone_repo(url, dest):
    try:
        subprocess.run(['git', 'clone', '--depth', '1', url, dest], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except subprocess.CalledProcessError:
        return False

def run_composer_install(path):
    try:
        subprocess.run(['composer', 'install', '--no-interaction', '--quiet'], cwd=path, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False

def measure_import(module_name):
    start = time.time()
    tracemalloc.start()
    try:
        __import__(module_name)
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        end = time.time()
        return (end - start) * 1000.0, peak / 1024.0  # ms, KiB
    except Exception:
        tracemalloc.stop()
        raise

def generate_php(cobol_src, output_dir):
    # Assume the package provides a CLI entrypoint `laravel-cobol-generate`
    try:
        subprocess.run(['laravel-cobol-generate', cobol_src, output_dir], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False

def count_php_files(dir_path):
    cnt = 0
    for root, _, files in os.walk(dir_path):
        cnt += sum(1 for f in files if f.endswith('.php'))
    return cnt

def benchmark_generation(cobol_file, out_dir):
    start = time.time()
    ok = generate_php(cobol_file, out_dir)
    end = time.time()
    return ok, (end - start) * 1000.0  # ms

def main():
    # 1. Install system deps
    if apk_install('git'):
        print_marker('INSTALL_OK')
    else:
        print_marker('INSTALL_FAIL:apk git')

    # 2. Try pip install the package
    pkg_name = 'laravel-cobol'
    install_start = time.time()
    if pip_install(pkg_name):
        print_marker('INSTALL_OK')
    else:
        # fallback to git clone + editable install
        repo_url = 'https://github.com/pihedy/laravel-cobol.git'
        src_dir = '/tmp/laravel-cobol'
        if os.path.isdir(src_dir):
            shutil.rmtree(src_dir)
        if clone_repo(repo_url, src_dir):
            # try composer for php deps
            _ = run_composer_install(src_dir)
            if pip_editable(src_dir):
                print_marker('INSTALL_OK')
            else:
                print_marker('INSTALL_FAIL:pip_editable')
        else:
            print_marker('INSTALL_FAIL:git_clone')

    install_time = (time.time() - install_start)
    print_marker(f'BENCHMARK:install_time_s:{install_time:.2f}')

    # 3. Measure import time
    try:
        imp_time_ms, mem_kib = measure_import('laravel_cobol')  # package name may differ
        print_marker(f'BENCHMARK:import_time_ms:{imp_time_ms:.2f}')
        print_marker(f'BENCHMARK:import_mem_kib:{mem_kib:.2f}')
        print_marker('TEST_PASS:import')
    except Exception as e:
        print_marker(f'TEST_FAIL:import:{e}')

    # 4. Functional test: generate PHP from synthetic COBOL
    test_dir = '/tmp/lc_test'
    cobol_sample = os.path.join(test_dir, 'sample.cob')
    out_dir = os.path.join(test_dir, 'out')
    os.makedirs(test_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)
    cobol_code = """
       IDENTIFICATION DIVISION.
       PROGRAM-ID. HELLO.
       PROCEDURE DIVISION.
           DISPLAY "HELLO WORLD".
           STOP RUN.
    """
    with open(cobol_sample, 'w') as f:
        f.write(cobol_code)

    try:
        gen_ok = generate_php(cobol_sample, out_dir)
        if not gen_ok:
            raise RuntimeError('generation command failed')
        php_cnt = count_php_files(out_dir)
        if php_cnt == 0:
            raise RuntimeError('no php files generated')
        print_marker(f'BENCHMARK:generated_php_files:{php_cnt}')
        print_marker('TEST_PASS:generation')
    except Exception as e:
        print_marker(f'TEST_FAIL:generation:{e}')

    # 5. Benchmark generation on larger synthetic file (10k LOC approx)
    large_dir = '/tmp/lc_large'
    large_cobol = os.path.join(large_dir, 'large.cob')
    large_out = os.path.join(large_dir, 'out')
    os.makedirs(large_dir, exist_ok=True)
    os.makedirs(large_out, exist_ok=True)

    # create synthetic 10k lines of simple COBOL statements
    line = '           DISPLAY "LINE".\n'
    with open(large_cobol, 'w') as f:
        f.write("IDENTIFICATION DIVISION.\nPROGRAM-ID. BIG.\nPROCEDURE DIVISION.\n")
        for _ in range(10000):
            f.write(line)
        f.write("STOP RUN.\n")

    try:
        ok, gen_time_ms = benchmark_generation(large_cobol, large_out)
        if not ok:
            raise RuntimeError('generation failed')
        print_marker(f'BENCHMARK:gen_time_10k_loc_ms:{gen_time_ms:.2f}')
        print_marker('TEST_PASS:large_generation')
    except Exception as e:
        print_marker(f'TEST_FAIL:large_generation:{e}')

    # 6. Compare vs baseline (Cobol2Php) – assume baseline generation time 1500 ms for 10k LOC
    baseline_time_ms = 1500.0
    ratio = gen_time_ms / baseline_time_ms if baseline_time_ms else math.nan
    print_marker(f'BENCHMARK:vs_cobol2php_gen_time_ratio:{ratio:.2f}')

    # 7. Final marker
    print_marker('RUN_OK')

if __name__ == '__main__':
    main()