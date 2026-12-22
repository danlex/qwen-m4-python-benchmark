"""Exploratory test pass in fresh, fuel-limited CPython/WASI instances.

This adapter never runs candidate or HumanEval source in the host interpreter.
No directories, inherited environment, network handles or host stdin are provided.
"""
import argparse
from pathlib import Path
import sys

from extract import code_block, read, write
from tasks import ROOT, digest, load

WASM = ('https://github.com/vmware-archive/webassembly-language-runtimes/releases/'
        'download/python/3.12.0%2B20231211-040d5a6/python-3.12.0.wasm')
WASM_HASH = 'e5dc5a398b07b54ea8fdb503bf68fb583d533f10ec3f930963e02b9505f7a763'
FUEL = 1_500_000_000
MEMORY = 128*1024**2
# The following string is passed as data to the guest CPython interpreter only.
GUEST = """
import sys
candidate, tests, entry = sys.argv[1:4]
scope = {'__name__': 'candidate'}
def verdict():
    try:
        exec(compile(candidate, '<answer>', 'exec'), scope)
    except SyntaxError:
        return 'syntax'
    except BaseException:
        return 'load_error'
    if not callable(scope.get(entry)):
        return 'missing'
    try:
        exec(compile(tests, '<tests>', 'exec'), scope)
        scope['check'](scope[entry])
    except AssertionError:
        return 'assertion'
    except BaseException:
        return 'runtime'
    return 'pass'
print('BENCHMARK_RESULT=' + verdict(), flush=True)
"""


class Guest:
    def __init__(self, path, fuel=FUEL):
        import wasmtime as w
        self.w = w
        self.fuel = fuel
        if not path.is_file():
            raise FileNotFoundError(f'Download {WASM} to {path} first')
        raw = path.read_bytes()
        if digest(raw)!=WASM_HASH:
            raise ValueError('Wrong WASI interpreter digest')
        config = w.Config()
        config.consume_fuel = True
        config.parallel_compilation = False
        self.engine = w.Engine(config)
        self.module = w.Module(self.engine,raw)
        self.linker = w.Linker(self.engine)
        self.linker.define_wasi()

    def check(self, code, test, entry):
        w = self.w
        output = bytearray()

        def collect(chunk):
            output.extend(chunk[:max(0,4096-len(output))])
            return len(chunk)

        with w.Store(self.engine) as store:
            store.set_fuel(self.fuel)
            store.set_limits(memory_size=MEMORY, instances=1)
            wasi = w.WasiConfig()
            wasi.argv = ['python','-I','-B','-c',GUEST,code,test,entry]
            wasi.stdout_custom = collect
            store.set_wasi(wasi)
            try:
                guest = self.linker.instantiate(store,self.module)
                guest.exports(store)['_start'](store)
            except w.ExitTrap as exc:
                if exc.code!=0:
                    return 'guest_exit'
            except w.Trap:
                return 'limit_or_trap'
        result = bytes(output).strip().split(b'BENCHMARK_RESULT=')
        if len(result)!=2:
            return 'invalid_result'
        status = result[1].decode('ascii','replace')
        return status if status in ('pass','assertion','missing','syntax','runtime','load_error') else 'invalid_result'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path)
    parser.add_argument('--archive',type=Path)
    parser.add_argument('--wasm',type=Path,required=True)
    parser.add_argument('--smoke',action='store_true')
    parser.add_argument('--sensitivity',action='store_true',help='Repeat all tests with ten times the fuel')
    args = parser.parse_args()
    guest = Guest(args.wasm,FUEL*(10 if args.sensitivity else 1))
    toy = 'def check(f):\n    assert f(2)==4'
    for code,expected in [('def f(n): return n*2','pass'), ('def f(n): return n+1','assertion'),
                          ('def f():','syntax'),('pass','missing')]:
        got = guest.check(code,toy,'f')
        if got!=expected:
            sys.exit(f'WASI smoke test failed: {got}, expected {expected}')
    if args.smoke:
        print('WASI smoke checks passed')
        return
    tasks = load(args.archive)
    scores = []
    for i, t in enumerate(tasks):
        item = read(args.work / f'{i//4+1:02}.json')
        assert item['plan']['ids'][i%4]==t['task_id']
        text = item['report']['serial']['result']['answers'][i%4]['text']
        key = t['entry_point']
        reference = guest.check(t['prompt']+t['canonical_solution'],t['test'],key)
        generated = guest.check(code_block(text),t['test'],key)
        scores.append(dict(task=t['task_id'],text_sha256=digest(text.encode()),
                           reference=reference,generated=generated))
        if (i+1)%20==0:
            print(i+1,'tasks checked',flush=True)
    name = 'quality_10x.csv' if args.sensitivity else 'quality.csv'
    write(ROOT/'data'/name,scores)


if __name__=='__main__':
    main()
