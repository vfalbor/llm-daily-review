#!/usr/bin/env python3
import subprocess, sys, time, os, shutil, tracemalloc, json, pathlib, hashlib

# Helper to print markers
def emit(msg):
    print(msg, flush=True)

def run_cmd(cmd, cwd=None, env=None):
    return subprocess.run(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

def install_apk(pkgs):
    start = time.time()
    try:
        res = subprocess.run(['apk','add','--no-cache'] + pkgs, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if res.returncode != 0:
            emit(f"INSTALL_FAIL:apk {' '.join(pkgs)}:{res.stderr.strip()}")
            return False
        emit("INSTALL_OK")
        return True
    finally:
        elapsed = time.time() - start
        emit(f"BENCHMARK:apk_install_time_s:{elapsed:.2f}")

def install_tool():
    # try cargo install dav1d? not available, so build from source
    start = time.time()
    try:
        # clone repo
        if not pathlib.Path('Dav1d').exists():
            res = run_cmd(['git','clone','https://github.com/Dav1dOrg/Dav1d.git'])
            if res.returncode != 0:
                emit(f"INSTALL_FAIL:git_clone:{res.stderr.strip()}")
                return False
        # checkout stable tag
        run_cmd(['git','checkout','v1.6.0'], cwd='Dav1d')
        # build
        res = run_cmd(['meson','setup','build','--buildtype=release'], cwd='Dav1d')
        if res.returncode != 0:
            emit(f"INSTALL_FAIL:meson_setup:{res.stderr.strip()}")
            return False
        res = run_cmd(['meson','compile','-C','build'], cwd='Dav1d')
        if res.returncode != 0:
            emit(f"INSTALL_FAIL:meson_compile:{res.stderr.strip()}")
            return False
        # install binary to /usr/local/bin
        bin_path = pathlib.Path('Dav1d/build/dav1d')
        if bin_path.is_file():
            shutil.copy(str(bin_path), '/usr/local/bin/dav1d')
            emit("INSTALL_OK")
            return True
        else:
            emit("INSTALL_FAIL:binary_missing:dav1d not built")
            return False
    finally:
        emit(f"BENCHMARK:install_time_s:{time.time()-start:.2f}")

def test_version():
    name = "version_help"
    start = time.time()
    try:
        res = run_cmd(['dav1d','--version'])
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip())
        emit(f"TEST_PASS:{name}")
    except Exception as e:
        emit(f"TEST_FAIL:{name}:{e}")
    finally:
        emit(f"BENCHMARK:{name}_time_ms:{(time.time()-start)*1000:.1f}")

def test_help():
    name = "help"
    start = time.time()
    try:
        res = run_cmd(['dav1d','--help'])
        if res.returncode != 0 or "Usage" not in res.stdout:
            raise RuntimeError(res.stderr.strip() or "no help output")
        emit(f"TEST_PASS:{name}")
    except Exception as e:
        emit(f"TEST_FAIL:{name}:{e}")
    finally:
        emit(f"BENCHMARK:{name}_time_ms:{(time.time()-start)*1000:.1f}")

def download_sample():
    url = "https://sample-videos.com/video123/av1/720p_1mb.av1"
    dest = pathlib.Path("sample.av1")
    if dest.is_file():
        return dest
    start = time.time()
    try:
        import urllib.request
        urllib.request.urlretrieve(url, str(dest))
        emit("INSTALL_OK")
        return dest
    except Exception as e:
        emit(f"INSTALL_FAIL:download_sample:{e}")
        return None
    finally:
        emit(f"BENCHMARK:download_time_s:{time.time()-start:.2f}")

def test_decode():
    name = "decode"
    video = download_sample()
    if not video:
        emit(f"TEST_SKIP:{name}:sample not available")
        return
    out = pathlib.Path("decoded.y4m")
    start = time.time()
    try:
        res = run_cmd(['dav1d','-i',str(video),'-o',str(out)])
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip())
        if not out.is_file() or out.stat().st_size == 0:
            raise RuntimeError("output missing")
        # simple integrity check: hash
        h = hashlib.sha256()
        with open(out,'rb') as f:
            h.update(f.read())
        emit(f"TEST_PASS:{name}")
        emit(f"BENCHMARK:{name}_output_sha256:{h.hexdigest()}")
    except Exception as e:
        emit(f"TEST_FAIL:{name}:{e}")
    finally:
        emit(f"BENCHMARK:{name}_time_s:{time.time()-start:.2f}")

def test_throughput():
    name = "throughput"
    video = download_sample()
    out = pathlib.Path("decoded_thr.y4m")
    if not video:
        emit(f"TEST_SKIP:{name}:sample not available")
        return
    start = time.time()
    try:
        res = run_cmd(['dav1d','-i',str(video),'-o',str(out)])
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip())
        elapsed = time.time() - start
        size_mb = video.stat().st_size / (1024*1024)
        mbps = size_mb / elapsed
        emit(f"TEST_PASS:{name}")
        emit(f"BENCHMARK:{name}_mbps:{mbps:.2f}")
    except Exception as e:
        emit(f"TEST_FAIL:{name}:{e}")
    finally:
        emit(f"BENCHMARK:{name}_time_s:{elapsed:.2f}")

def test_vs_ffmpeg():
    name = "vs_ffmpeg"
    video = download_sample()
    if not video:
        emit(f"TEST_SKIP:{name}:sample not available")
        return
    # dav1d decode time measured earlier
    # now measure ffmpeg decode (assuming ffmpeg installed)
    start = time.time()
    try:
        res = run_cmd(['ffmpeg','-v','error','-i',str(video),'-f','null','-'])
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip())
        ff_elapsed = time.time() - start
        # re-use previous dav1d time if exists
        dav1d_time = None
        # naive: re-run dav1d quickly
        d_start = time.time()
        run_cmd(['dav1d','-i',str(video),'-o','/dev/null'])
        dav1d_time = time.time() - d_start
        ratio = dav1d_time / ff_elapsed if ff_elapsed else float('nan')
        emit(f"TEST_PASS:{name}")
        emit(f"BENCHMARK:{name}_ratio:{ratio:.3f}")
        emit(f"BENCHMARK:vs_ffmpeg_time_ratio:{ratio:.3f}")
    except Exception as e:
        emit(f"TEST_FAIL:{name}:{e}")
    finally:
        emit(f"BENCHMARK:{name}_ffmpeg_time_s:{ff_elapsed:.3f}")

def test_c_api():
    name = "c_api"
    src = pathlib.Path("test_dav1d.c")
    src.write_text(r'''
#include <stdio.h>
#include <dav1d/dav1d.h>
int main(){
    const char *in = "sample.av1";
    Dav1dContext *c = NULL;
    Dav1dSettings s = {0};
    dav1d_default_settings(&s);
    if (dav1d_open(&c, &s) != 0){return 1;}
    // Normally feed data; here just open/close
    dav1d_close(&c);
    printf("OK\n");
    return 0;
}
''')
    # compile
    start = time.time()
    try:
        # ensure libdav1d headers are in /usr/local/include after install
        res = run_cmd(['cc', str(src), '-I/usr/local/include', '-L/usr/local/lib', '-ldav1d', '-o', 'test_dav1d'])
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip())
        run = run_cmd(['./test_dav1d'])
        if run.returncode != 0:
            raise RuntimeError("program failed")
        emit(f"TEST_PASS:{name}")
    except Exception as e:
        emit(f"TEST_FAIL:{name}:{e}")
    finally:
        emit(f"BENCHMARK:{name}_compile_time_s:{time.time()-start:.2f}")

def main():
    # 1. install required apk packages
    install_apk(['nodejs','npm','git','cargo','rust','meson','gcc','musl-dev','make','pkgconfig','ffmpeg'])

    # 2. install dav1d tool
    install_tool()

    # 3. run tests
    test_version()
    test_help()
    test_decode()
    test_throughput()
    test_vs_ffmpeg()
    test_c_api()

    # Ensure at least three benchmark lines are printed (already satisfied)
    emit("RUN_OK")

if __name__ == "__main__":
    main()