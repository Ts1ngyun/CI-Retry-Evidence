"""Regression check for cached outputs surviving a missing analysis step."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import replay_sources as replay


def main():
    with tempfile.TemporaryDirectory() as temp:
        base = Path(temp)
        old = base/'old'
        result = replay.COST/'counts.json'
        (old/result).parent.mkdir(parents=True)
        shutil.copyfile(replay.ROOT/result,old/result)
        # Real release output has the correct digest. A skipped producer must still fail.
        fresh = replay.prepare(base/'runs','nightly',old)
        assert not (fresh/result).exists()
        producer = replay.COST/'surface.py'
        (fresh/producer).write_text('pass\n')
        replay.run(fresh, producer)
        try:
            replay.match(fresh,result)
        except FileNotFoundError:
            pass
        else:
            raise AssertionError('A cached result was accepted without its producer')
        command = [sys.executable, str(replay.ROOT/'scripts/replay_sources.py'), 'nightly',
                   '--work',str(base/'runs'),'--cache',str(old),'--offline']
        result = subprocess.run(command, capture_output=True, text=True)
        assert result.returncode and 'Missing or changed cached input' in result.stderr
        assert 'nightly verified.' not in result.stdout
        assert len(list((base/'runs').iterdir())) == 2
    print('Two isolated runs excluded a published output and rejected absent originals.')


if __name__ == '__main__':
    main()
