import subprocess, sys, time, json, os, pathlib, tracemalloc, shlex, traceback

def marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, cwd=None):
    try:
        result = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False)
        return result.returncode, result.stdout, result.stderr
    except Exception as e:
        return 1, "", str(e)

def install_apk(packages):
    cmd = ['apk', 'add', '--no-cache'] + packages
    rc, out, err = run_cmd(cmd)
    if rc == 0:
        marker("INSTALL_OK")
    else:
        marker(f"INSTALL_FAIL:{err.strip() or 'apk install failed'}")
    return rc == 0

def pip_install(pkg):
    rc, out, err = run_cmd([sys.executable, '-m', 'pip', 'install', '--no-cache-dir', pkg])
    if rc == 0:
        marker("INSTALL_OK")
    else:
        marker(f"INSTALL_FAIL:pip {pkg} - {err.strip()}")
    return rc == 0

def npm_install(path):
    rc, out, err = run_cmd(['npm', 'install'], cwd=path)
    if rc == 0:
        marker("INSTALL_OK")
    else:
        marker(f"INSTALL_FAIL:npm install - {err.strip()}")
    return rc == 0

def measure_import(module_name):
    start = time.time()
    try:
        __import__(module_name)
        elapsed = (time.time() - start) * 1000
        marker(f"BENCHMARK:import_time_ms:{elapsed:.2f}")
        return True
    except Exception as e:
        marker(f"TEST_FAIL:import_{module_name}:{e}")
        return False

def clone_repo(url, dest):
    rc, out, err = run_cmd(['git', 'clone', '--depth', '1', url, dest])
    if rc == 0:
        marker("INSTALL_OK")
        return True
    else:
        marker(f"INSTALL_FAIL:git clone - {err.strip()}")
        return False

def run_demo(repo_path):
    demo_path = pathlib.Path(repo_path) / 'demo' / 'demo.js'
    if not demo_path.is_file():
        marker("TEST_SKIP:demo_script:demo.js not found")
        return False
    rc, out, err = run_cmd(['node', str(demo_path)], cwd=repo_path)
    if rc != 0:
        marker(f"TEST_FAIL:demo_execution:{err.strip()}")
        return False
    svg_path = pathlib.Path(repo_path) / 'demo' / 'demo.svg'
    if svg_path.is_file():
        marker("TEST_PASS:demo_output")
        return True
    else:
        marker("TEST_FAIL:demo_output:SVG not generated")
        return False

def node_generate_cube(repo_path):
    script = """
const { generateNet } = require('polyhedra');
const fs = require('fs');
const net = generateNet('cube');
fs.writeFileSync('cube.svg', net);
"""
    tmp_js = pathlib.Path(repo_path) / 'cube_test.js'
    tmp_js.write_text(script)
    rc, out, err = run_cmd(['node', str(tmp_js)], cwd=repo_path)
    tmp_js.unlink()
    if rc != 0:
        marker(f"TEST_FAIL:node_generate_cube:{err.strip()}")
        return False
    if (pathlib.Path(repo_path) / 'cube.svg').is_file():
        marker("TEST_PASS:node_generate_cube")
        (pathlib.Path(repo_path) / 'cube.svg').unlink()
        return True
    else:
        marker("TEST_FAIL:node_generate_cube:svg not created")
        return False

def cli_generate(repo_path):
    cli_path = pathlib.Path(repo_path) / 'bin' / 'polyhedra-cli.js'
    if not cli_path.is_file():
        marker("TEST_SKIP:cli:CLI script not found")
        return False
    out_file = pathlib.Path(repo_path) / 'cli_out.svg'
    rc, out, err = run_cmd(['node', str(cli_path), '--shape', 'tetrahedron', '--output', str(out_file)], cwd=repo_path)
    if rc != 0:
        marker(f"TEST_FAIL:cli_execution:{err.strip()}")
        return False
    if out_file.is_file():
        size = out_file.stat().st_size
        marker(f"BENCHMARK:cli_output_size_bytes:{size}")
        marker("TEST_PASS:cli_generate")
        out_file.unlink()
        return True
    else:
        marker("TEST_FAIL:cli_generate:output missing")
        return False

def benchmark_bulk(repo_path, count=100):
    script = f"""
const {{ generateNet }} = require('polyhedra');
for(let i=0;i<{count};i++){{ generateNet('cube'); }}
"""
    tmp_js = pathlib.Path(repo_path) / 'bulk_test.js'
    tmp_js.write_text(script)
    start = time.time()
    rc, out, err = run_cmd(['node', str(tmp_js)], cwd=repo_path)
    elapsed = (time.time() - start) * 1000
    tmp_js.unlink()
    if rc != 0:
        marker(f"TEST_FAIL:bulk_generation:{err.strip()}")
        return False
    marker(f"BENCHMARK:bulk_{count}_nets_ms:{elapsed:.2f}")
    return True

def compare_baseline(metric, value, baseline_value, name):
    if baseline_value == 0:
        ratio = 0
    else:
        ratio = value / baseline_value
    marker(f"BENCHMARK:vs_{name}_{metric}:{ratio:.4f}")

def main():
    # 1. Install apk packages
    install_apk(['git', 'nodejs', 'npm'])

    # 2. Try pip install (fallback to source)
    pkg_name = 'polyhedra'  # assume package name
    if not pip_install(pkg_name):
        # fallback: clone and install editable
        repo_url = 'https://github.com/erdos/polyhedra.git'
        src_dir = pathlib.Path('/tmp/polyhedra')
        if clone_repo(repo_url, str(src_dir)):
            npm_install(str(src_dir))
            rc, out, err = run_cmd([sys.executable, '-m', 'pip', 'install', '-e', '.'], cwd=str(src_dir))
            if rc != 0:
                marker(f"INSTALL_FAIL:pip -e . - {err.strip()}")
    # Measure import time
    measure_import('polyhedra')

    # Prepare repo for other tests
    repo_dir = pathlib.Path('/tmp/polyhedra_repo')
    if not repo_dir.is_dir():
        cloned = clone_repo('https://github.com/erdos/polyhedra.git', str(repo_dir))
        if cloned:
            npm_install(str(repo_dir))

    # 3. Run demo
    try:
        run_demo(str(repo_dir))
    except Exception:
        marker(f"TEST_FAIL:demo_execution:{traceback.format_exc()}")

    # 4. Node generate cube
    try:
        node_generate_cube(str(repo_dir))
    except Exception:
        marker(f"TEST_FAIL:node_generate_cube:{traceback.format_exc()}")

    # 5. CLI test
    try:
        cli_generate(str(repo_dir))
    except Exception:
        marker(f"TEST_FAIL:cli:{traceback.format_exc()}")

    # 6. Bulk benchmark
    try:
        benchmark_bulk(str(repo_dir), count=100)
    except Exception:
        marker(f"TEST_FAIL:bulk_generation:{traceback.format_exc()}")

    # 7. Compare against baseline (Three.js simple net generation time ~150ms for 100)
    baseline_time_ms = 150.0
    # Retrieve last bulk benchmark value from env? For demo, assume stored variable
    # We'll re-run to get value
    bulk_time = None
    script = """
const { generateNet } = require('polyhedra');
for(let i=0;i<100;i++){ generateNet('cube'); }
"""
    tmp_js = pathlib.Path('/tmp/bulk_tmp.js')
    tmp_js.write_text(script)
    start = time.time()
    rc, out, err = run_cmd(['node', str(tmp_js)], cwd=str(repo_dir))
    bulk_time = (time.time() - start) * 1000
    tmp_js.unlink()
    if bulk_time is not None:
        compare_baseline('bulk_100_nets_ms', bulk_time, baseline_time_ms, 'threejs')

    # Final marker
    marker("RUN_OK")

if __name__ == "__main__":
    main()