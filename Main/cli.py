"""Command line interface for creating BMKG weather maps.

main() reads the arguments, resolves the input files into maps, then runs each
map. Stdout carries only the paths of the files made;
everything else, the package's status lines included, goes to stderr.
"""

import argparse
from contextlib import redirect_stdout
import datetime
import os
import sys
import tempfile
import traceback

from . import run
from .config import NO_REGION as _NO_REGION


_CODES = tuple(run.MAPS_ALL)
_CHECK_ARGS = 'check the command arguments and map selection'


class _BadArgument(ValueError):
    """A BAD_ARG stop: exit code 2, one ERROR line, nothing run."""

    def __init__(self, what, fix=_CHECK_ARGS):
        super().__init__(what)
        self.what, self.fix = what, fix


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        print(f"ERROR create_map BAD_ARG: {message} | fix: run create_map --help", file=sys.stderr)
        raise SystemExit(2)


# =============================================================================
# ERROR LINES AND LOGS
# =============================================================================

def _error_line(code, what, fix, log=None):
    what = ' '.join(str(what).split())  # one line, even for multi-line messages
    line = f"ERROR create_map {code}: {what} | fix: {fix}"
    if log:
        line += f" | log: {log}"
    print(line, file=sys.stderr)


class _Tee:
    """Forward writes to a stream and remember whether the last text ended a line."""

    def __init__(self, stream):
        self._stream = stream
        self.last = '\n'

    def write(self, text):
        if text:
            self.last = text[-1]
        return self._stream.write(text)

    def __getattr__(self, name):
        return getattr(self._stream, name)


def _end_line(tee):
    """Finish a status line (the package prints with end='') before an ERROR line."""
    if tee.last != '\n':
        print(file=sys.stderr)
        tee.last = '\n'


def main(argv=None):
    parser = _Parser(
        prog='create_map',
        description='Create BMKG weather maps from input files.',
        epilog=('Example: create_map pch_ensMean.2026.01_ver_2025.12.01.csv '
                '--provinsi "Papua Barat, Papua Barat Daya"\n'
                'Set CREATE_MAP_IDW_NO_LOG=1 to disable execution logging.'),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument('files', nargs='*', help='input CSV, XLS, or XLSX files')
    parser.add_argument('--forecast', metavar='FILE', help='file to use as forecast input')
    parser.add_argument('--analysis', metavar='FILE', help='file to use as analysis input')
    parser.add_argument('--jenis', choices=('Prakiraan', 'Probabilistik', 'Analisis', 'HTH', 'Normal'))
    parser.add_argument('--tipe', choices=('Curah Hujan', 'Sifat Hujan', 'SPI'))
    parser.add_argument('--skala', choices=('Bulanan', 'Dasarian'))
    parser.add_argument('--year', type=int)
    parser.add_argument('--month', type=int)
    parser.add_argument('--dasarian', type=int)
    parser.add_argument('--version', metavar='YYYY-MM-DD')
    parser.add_argument('--provinsi', help='province names, comma-separated')
    parser.add_argument('--kabupaten', help='district names, comma-separated')
    parser.add_argument('--all-versions', action='store_true', help='include backup versions')
    parser.add_argument('--maps', help='comma-separated map codes')
    parser.add_argument('--list', action='store_true', help='list resolved maps and exit')
    parser.add_argument('--list-regions', action='store_true', help='list provinces and districts and exit')
    parser.add_argument('--station', metavar='TEXT')
    parser.add_argument('--out', default=os.getcwd(), metavar='DIR')
    parser.add_argument('--png-only', action='store_true')
    parser.add_argument('--no-depth', action='store_true')
    parser.add_argument('--word', action='store_true')
    parser.add_argument('--csv', action='store_true')
    parser.add_argument('--verif-mode', choices=('kuantitatif', 'kualitatif'), default='kuantitatif')
    args = parser.parse_args(argv)
    # Stdout carries only paths: everything else the packages print (xlrd binds
    # its warning stream to sys.stdout on first import) goes to stderr.
    real_out = sys.stdout
    tee = _Tee(sys.stderr)
    with redirect_stdout(tee):
        if args.list_regions:
            from . import static
            for province, districts in static.list_regions().items():
                print(f"{province}: {', '.join(districts)}", file=real_out)
            return 0

        try:
            if args.word and args.png_only:
                raise _BadArgument('--word cannot be combined with --png-only', 'drop either --word or --png-only')
            if not args.list and not args.provinsi and not args.kabupaten:
                raise _BadArgument(*_NO_REGION)
            try:
                entries, paths = run.resolve_inputs(
                    args.files, forecast=args.forecast, analysis=args.analysis,
                    jenis=args.jenis, tipe=args.tipe, skala=args.skala,
                    year=args.year, month=args.month, dasarian=args.dasarian, version=args.version)
            except ValueError as exc:
                raise _BadArgument(str(exc)) from None
            wanted = None
            if args.maps is not None:
                wanted = [part.strip().upper() for part in args.maps.split(',') if part.strip()]
                unknown = [code for code in wanted if code not in _CODES]
                if unknown:
                    raise _BadArgument(f"unknown map code {unknown[0]!r}; choose from {', '.join(_CODES)}")
                wanted = set(wanted)
            selected = [entry for entry in entries
                        if (args.all_versions or not entry.get('cadangan'))
                        and (wanted is None or entry['code'] in wanted)]
            if not selected:
                raise _BadArgument('map selection leaves no maps')
            if args.word and all(entry['code'] == 'BIAS' for entry in selected):
                raise _BadArgument('--word is not supported for BIAS', 'drop --word or pick other maps with --maps')
            if args.list:
                for entry in selected:
                    version = ''
                    if entry.get('year_ver'):
                        day = entry.get('version_day')
                        version = (f"{entry['year_ver']}-{entry['month_ver']:02d}-{day:02d}" if day else
                                   f"{entry['year_ver']}-{entry['month_ver']:02d}-das{entry['dasarian_ver']}")
                    when = f"{entry.get('year') or ''}-{entry.get('month') or ''}"
                    if entry.get('dasarian'):
                        when += f"-das{entry['dasarian']}"
                    period = when.rstrip('-')
                    files = [entry.get('file'), entry.get('file_pembanding')]
                    source = ', '.join(os.path.basename(name) for name in files if name)
                    backup = ' (cadangan)' if entry.get('cadangan') else ''
                    print(f"{entry['code']} {entry['skala']} {period} version={version} files={source}{backup}", file=real_out)
                return 0
            from . import static
            provinsi = static.split_names(args.provinsi)
            kabupaten = static.split_names(args.kabupaten)
            try:
                static.resolve_region(provinsi, kabupaten)  # stop on a bad name before any map runs
            except static.RegionError as exc:
                _error_line(exc.code, exc.what, exc.fix)
                return 2
        except _BadArgument as exc:
            _error_line('BAD_ARG', exc.what, exc.fix)
            return 2
        except FileNotFoundError as exc:
            _error_line('NOT_FOUND', f"input file not found: {exc.filename or exc}", 'check the input file path')
            return 2
        except Exception as exc:
            log_dir = os.path.join(tempfile.gettempdir(), 'create_map', 'logs')
            os.makedirs(log_dir, exist_ok=True)
            stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
            path = os.path.join(log_dir, f'{stamp}-{os.getpid()}.log')
            with open(path, 'w', encoding='utf-8') as stream:
                traceback.print_exception(type(exc), exc, exc.__traceback__, file=stream)
            logs = sorted((os.path.join(log_dir, name) for name in os.listdir(log_dir)
                           if name.endswith('.log')), key=os.path.getmtime, reverse=True)
            for old in logs[50:]:
                try:
                    os.remove(old)
                except OSError:
                    pass
            _error_line('INTERNAL', str(exc), 'check the logged traceback', path)
            return 1

        if os.environ.get('CREATE_MAP_IDW_NO_LOG') == '1':
            from .config import cfg
            cfg.skip_logging = True

        options = {'png': args.png_only, 'laut': not args.no_depth, 'word': args.word,
                   'csv': args.csv, 'verif_mode': args.verif_mode}
        if args.station is not None:
            options['stasiun'] = args.station
        # Bias has no Word report: with other maps selected it is skipped, not an error.
        if args.word and any(entry['code'] == 'BIAS' for entry in selected):
            print('WARN create_map WORD_SKIPPED: no Word file for Bias maps | '
                  'fix: none needed; the other maps get theirs', file=sys.stderr)
        out_dir = os.path.abspath(args.out)
        made = []
        taken = []
        failed = False
        interrupted = False

        def add_new_files(before):
            """Report the files a crashed or stopped map wrote before it ended."""
            try:
                new_files = {entry.path for entry in os.scandir(out_dir) if entry.is_file()}
            except OSError:
                new_files = set()
            for path in sorted(new_files - before):
                path = os.path.abspath(path)
                if path not in made:
                    made.append(path)

        for entry in selected:
            resolved = dict(entry, opsi=dict(options, word=options['word'] and entry['code'] != 'BIAS'))
            try:
                before = {item.path for item in os.scandir(out_dir) if item.is_file()}
            except OSError:
                before = set()
            try:
                name, files, _ = run.create_map(resolved, paths, provinsi, kabupaten, out_dir, taken=tuple(taken))
                _end_line(tee)
                made.extend(os.path.abspath(path) for path in files)
                taken.append(name)
            except run.MissingOutputs as exc:
                failed = True
                _end_line(tee)
                made.extend(os.path.abspath(path) for path in exc.files)
                taken.append(exc.name)
                for kind, label, _reason in exc.missing:
                    output = 'Word' if kind == 'word' else f"{kind} {label}".strip()
                    _error_line('TOOL_FAILED', f"map {exc.name} is missing {output}",
                                'check the map output and the Word generation message')
            except KeyboardInterrupt:
                interrupted = True
                _end_line(tee)
                add_new_files(before)
                _error_line('INTERRUPTED', 'stopped by the user', 'run the command again')
                break
            except Exception as exc:
                failed = True
                _end_line(tee)
                add_new_files(before)
                log_dir = os.path.join(tempfile.gettempdir(), 'create_map', 'logs')
                os.makedirs(log_dir, exist_ok=True)
                stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
                path = os.path.join(log_dir, f'{stamp}-{os.getpid()}.log')
                with open(path, 'w', encoding='utf-8') as stream:
                    traceback.print_exception(type(exc), exc, exc.__traceback__, file=stream)
                logs = sorted((os.path.join(log_dir, name) for name in os.listdir(log_dir)
                               if name.endswith('.log')), key=os.path.getmtime, reverse=True)
                for old in logs[50:]:
                    try:
                        os.remove(old)
                    except OSError:
                        pass
                _error_line('TOOL_FAILED', f"map {entry['code']} failed: {exc}",
                            'check the logged traceback', path)
        for path in made:
            print(path, file=real_out)
        if interrupted:
            return 130
        return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
