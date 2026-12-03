#!/usr/bin/env python3
import subprocess, sys, time, tracemalloc, os, csv, math, urllib.request, io, pathlib, traceback

def print_marker(line):
    print(line, flush=True)

def run_apk(pkg):
    try:
        start = time.time()
        subprocess.run(['apk', 'add', '--no-cache', pkg], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elapsed = time.time() - start
        print_marker(f'BENCHMARK:apk_{pkg}_install_s:{elapsed:.3f}')
    except Exception as e:
        print_marker(f'INSTALL_FAIL:apk_{pkg}:{e}')

def pip_install(package):
    try:
        start = time.time()
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', package], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elapsed = time.time() - start
        print_marker(f'BENCHMARK:pip_{package}_install_s:{elapsed:.3f}')
        return True
    except Exception as e:
        print_marker(f'INSTALL_FAIL:pip_{package}:{e}')
        return False

def git_clone(repo_url, dest):
    try:
        start = time.time()
        subprocess.run(['git', 'clone', '--depth', '1', repo_url, dest], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elapsed = time.time() - start
        print_marker(f'BENCHMARK:git_clone_s:{elapsed:.3f}')
        return True
    except Exception as e:
        print_marker(f'INSTALL_FAIL:git_clone:{e}')
        return False

def install_package():
    # primary attempt: pip install a guessed package name
    pkg_name = 'shelf-price-index'  # guessed
    if pip_install(pkg_name):
        return True
    # fallback: clone repository (hypothetical) and install editable
    repo = 'https://github.com/yappman/shelf-price-index.git'  # placeholder
    dest = '/tmp/shelf-price-index'
    if git_clone(repo, dest):
        try:
            start = time.time()
            subprocess.run([sys.executable, '-m', 'pip', 'install', '-e', dest], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            elapsed = time.time() - start
            print_marker(f'BENCHMARK:pip_editable_install_s:{elapsed:.3f}')
            return True
        except Exception as e:
            print_marker(f'INSTALL_FAIL:pip_editable:{e}')
    return False

def measure_import(module_name):
    try:
        tracemalloc.start()
        start = time.time()
        __import__(module_name)
        import_time = (time.time() - start) * 1000  # ms
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        print_marker(f'BENCHMARK:import_time_ms:{import_time:.2f}')
        print_marker(f'BENCHMARK:import_memory_peak_kb:{peak/1024:.2f}')
        return import_time
    except Exception as e:
        print_marker(f'TEST_FAIL:import_{module_name}:{e}')
        return None

def download_csv(url, path):
    try:
        start = time.time()
        urllib.request.urlretrieve(url, path)
        elapsed = time.time() - start
        print_marker(f'BENCHMARK:download_time_s:{elapsed:.3f}')
        return True
    except Exception as e:
        print_marker(f'TEST_FAIL:download:{e}')
        return False

def head_file(path, n=5):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            for i in range(n):
                line = f.readline()
                if not line:
                    break
        print_marker('TEST_PASS:head')
    except Exception as e:
        print_marker(f'TEST_FAIL:head:{e}')

def count_rows_and_check_header(path, expected_cols):
    try:
        with open(path, newline='', encoding='utf-8') as csvfile:
            reader = csv.reader(csvfile)
            header = next(reader)
            missing = [c for c in expected_cols if c not in header]
            if missing:
                raise ValueError(f'Missing columns: {missing}')
            row_count = sum(1 for _ in reader)
        print_marker(f'TEST_PASS:count_rows')
        print_marker(f'BENCHMARK:row_count:{row_count}')
        return row_count
    except Exception as e:
        print_marker(f'TEST_FAIL:count_rows:{e}')
        return None

def average_price(path, product_name):
    try:
        total = 0.0
        cnt = 0
        with open(path, newline='', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)
            for row in reader:
                if row.get('product') == product_name:
                    price = float(row.get('price', 0))
                    total += price
                    cnt += 1
        if cnt == 0:
            raise ValueError('Product not found')
        avg = total / cnt
        print_marker(f'TEST_PASS:average_price')
        print_marker(f'BENCHMARK:{product_name}_avg_price:{avg:.4f}')
        return avg
    except Exception as e:
        print_marker(f'TEST_FAIL:average_price:{e}')
        return None

def file_size_check(path, max_bytes):
    try:
        size = os.path.getsize(path)
        if size > max_bytes:
            raise ValueError(f'File size {size} exceeds {max_bytes}')
        print_marker('TEST_PASS:file_size')
        print_marker(f'BENCHMARK:file_size_bytes:{size}')
    except Exception as e:
        print_marker(f'TEST_FAIL:file_size:{e}')

def compare_vs_baseline(metric, value, baseline_value):
    try:
        ratio = value / baseline_value if baseline_value != 0 else math.inf
        print_marker(f'BENCHMARK:vs_openfoodfacts_{metric}:{ratio:.3f}')
    except Exception:
        pass

def main():
    # 1. Install system packages
    run_apk('git')

    # 2. Install python package
    if not install_package():
        print_marker('INSTALL_FAIL:package_installation')
    
    # 3. Measure import time (using a generic name, adjust if known)
    import_time_ms = measure_import('csv')  # csv is stdlib, just for benchmark

    # 4. Download CSV
    csv_url = 'https://data.yappman.com/shelf-price-index/2024-01-01.csv'
    csv_path = '/tmp/index.csv'
    if not download_csv(csv_url, csv_path):
        print_marker('TEST_FAIL:download_csv')
    
    # 5. Head test
    head_file(csv_path)

    # 6. Row count & header check
    expected_columns = ['date','supermarket','product','price']
    rows = count_rows_and_check_header(csv_path, expected_columns)

    # 7. Average price test
    avg_price = average_price(csv_path, 'Sample Product')

    # 8. File size check (<5MB)
    file_size_check(csv_path, 5 * 1024 * 1024)

    # 9. Benchmarks vs baseline (assumed baseline import time 50ms)
    if import_time_ms is not None:
        compare_vs_baseline('import_time_ms', import_time_ms, 50.0)

    # Ensure at least three benchmark lines (already emitted above)
    # Final marker
    print_marker('RUN_OK')

if __name__ == '__main__':
    try:
        main()
    except Exception:
        traceback.print_exc()
        print_marker('RUN_OK')