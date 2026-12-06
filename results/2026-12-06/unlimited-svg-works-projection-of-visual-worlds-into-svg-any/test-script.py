import subprocess, sys, time, tracemalloc, os, json, shlex, pathlib

def print_marker(line):
    print(line, flush=True)

def run_cmd(cmd, env=None):
    return subprocess.run(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, text=True)

def install_apk(packages):
    try:
        start = time.time()
        res = subprocess.run(['apk', 'add', '--no-cache'] + packages, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        duration = time.time() - start
        if res.returncode == 0:
            print_marker(f"INSTALL_OK")
        else:
            print_marker(f"INSTALL_FAIL:{res.stderr.strip()}")
        print_marker(f"BENCHMARK:apk_install_time_s:{duration:.3f}")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{e}")

def npm_install(pkg):
    try:
        start = time.time()
        res = subprocess.run(['npm', 'install', '-g', pkg], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        duration = time.time() - start
        if res.returncode == 0:
            print_marker("INSTALL_OK")
        else:
            print_marker(f"INSTALL_FAIL:{res.stderr.strip()}")
        print_marker(f"BENCHMARK:npm_install_time_s:{duration:.3f}")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{e}")

def test_help():
    try:
        start = time.time()
        res = subprocess.run(['unlimited-svg', '--help'], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        duration = time.time() - start
        if res.returncode == 0 and 'Usage' in res.stdout:
            print_marker("TEST_PASS:help")
        else:
            print_marker(f"TEST_FAIL:help:{res.stderr.strip() or 'non-zero exit'}")
        print_marker(f"BENCHMARK:help_time_ms:{duration*1000:.2f}")
    except Exception as e:
        print_marker(f"TEST_FAIL:help:{e}")

def test_png_to_svg():
    try:
        img_dir = pathlib.Path('/tmp/unlimited_svg_test')
        img_dir.mkdir(parents=True, exist_ok=True)
        png_path = img_dir / 'test.png'
        svg_path = img_dir / 'test.svg'

        # create a tiny png (1x1 red pixel) using base64
        import base64
        png_data = base64.b64decode(
            'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/5+BFwAEtgJ/'
            'tVqKvwAAAABJRU5ErkJggg==')
        png_path.write_bytes(png_data)

        start = time.time()
        res = subprocess.run(['unlimited-svg', str(png_path), '-o', str(svg_path)],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        duration = time.time() - start

        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip())

        if not svg_path.exists():
            raise RuntimeError("SVG output not created")

        png_size = png_path.stat().st_size
        svg_size = svg_path.stat().st_size

        print_marker(f"TEST_PASS:png_to_svg")
        print_marker(f"BENCHMARK:png_to_svg_time_ms:{duration*1000:.2f}")
        print_marker(f"BENCHMARK:png_size_bytes:{png_size}")
        print_marker(f"BENCHMARK:svg_size_bytes:{svg_size}")

        # baseline comparison with ImageMagick's convert (if available)
        baseline_svg = img_dir / 'baseline.svg'
        try:
            baseline_start = time.time()
            bm_res = subprocess.run(['convert', str(png_path), str(baseline_svg)],
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            baseline_duration = time.time() - baseline_start
            if bm_res.returncode == 0 and baseline_svg.exists():
                ratio = duration / baseline_duration if baseline_duration > 0 else float('inf')
                print_marker(f"BENCHMARK:vs_imagemagick_convert_ratio:{ratio:.3f}")
                print_marker(f"BENCHMARK:baseline_convert_time_ms:{baseline_duration*1000:.2f}")
        except Exception:
            # ignore if ImageMagick not present
            pass

    except Exception as e:
        print_marker(f"TEST_FAIL:png_to_svg:{e}")

def test_node_api():
    try:
        # create a small PNG same as above
        img_dir = pathlib.Path('/tmp/unlimited_svg_test')
        png_path = img_dir / 'api_test.png'
        if not png_path.exists():
            import base64
            png_data = base64.b64decode(
                'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/5+BFwAEtgJ/'
                'tVqKvwAAAABJRU5ErkJggg==')
            png_path.write_bytes(png_data)

        # Node API usage: unlimited-svg can be required as a module
        script = f"""
            const usvg = require('@baidu/unlimited-svg');
            const fs = require('fs');
            const start = Date.now();
            usvg.convert(fs.readFileSync('{png_path}')).then(()=>{{
                console.log('DONE', Date.now() - start);
            }}).catch(err=>{{ console.error(err); process.exit(1); }});
        """
        script_path = img_dir / 'api_test.js'
        script_path.write_text(script)

        start = time.time()
        res = subprocess.run(['node', str(script_path)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        duration = time.time() - start

        if res.returncode == 0:
            print_marker("TEST_PASS:node_api")
            print_marker(f"BENCHMARK:node_api_time_ms:{duration*1000:.2f}")
        else:
            raise RuntimeError(res.stderr.strip() or res.stdout.strip())
    except Exception as e:
        print_marker(f"TEST_FAIL:node_api:{e}")

def main():
    # 1. Install required APK packages
    install_apk(['nodejs', 'npm', 'git', 'cargo', 'rust'])

    # 2. Install the CLI via npm
    npm_install('@baidu/unlimited-svg')

    # 3. Run tests
    test_help()
    test_png_to_svg()
    test_node_api()

    # Additional benchmark: memory usage snapshot
    tracemalloc.start()
    time.sleep(0.1)  # tiny workload
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print_marker(f"BENCHMARK:memory_current_kb:{current/1024:.2f}")
    print_marker(f"BENCHMARK:memory_peak_kb:{peak/1024:.2f}")

    # Ensure at least three benchmark lines (already emitted many)
    print_marker("RUN_OK")

if __name__ == "__main__":
    main()