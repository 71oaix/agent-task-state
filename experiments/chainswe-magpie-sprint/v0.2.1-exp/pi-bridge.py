"""Private stdio bridge between the Pi extension and the witness executor."""
import json
from pathlib import Path
import shutil
import sys
import tempfile

from harness import Claim, Executor, Review


def main():
    original, config, decision_file = map(Path, sys.argv[1:])
    claims = []
    for entry in json.loads(config.read_text()):
        entry['anchors'] = tuple(tuple(anchor) for anchor in entry['anchors'])
        claims.append(Claim(**entry))
    review = Review(Executor())
    evidence = {}
    previous = None
    with tempfile.TemporaryDirectory(prefix='witness-pi-', dir='/tmp') as directory:
        for line in sys.stdin:
            message = json.loads(line)
            work = Path(message.get('workspace', original))
            if work != original or work.is_symlink():
                raise ValueError('Unrecognized experiment workspace')
            rows = []
            diagnostics = []
            decisions = {}
            try:
                if decision_file.exists():
                    decisions = json.loads(decision_file.read_text())
                    if not isinstance(decisions, dict):
                        raise ValueError('Expected decision map')
            except (OSError, ValueError) as error:
                diagnostics.append(f'Invalid decision file: {error}')
            for claim in claims:
                decision = decisions.get(claim.id)
                if isinstance(decision, dict) and decision.get('status') == 'SUPERSEDED':
                    try:
                        review.supersede(claim, decision.get('authority', ''), decision.get('reason', ''))
                    except (AttributeError, ValueError) as error:
                        diagnostics.append(f'{claim.id}: {error}')
                row = review.check(claim, previous or work, work, phase=message['phase'], prime=previous is None)
                rows.append(row)
                state = row['state']
                key = (claim.id, state.get('snapshot'))
                if row['alerts']:
                    evidence[key] = row['alerts'][0]
                if state.get('verdict') == 'FAIL' and key in evidence:
                    row['failure'] = evidence[key]
            snapshot = Path(directory) / ('right' if previous and previous.name == 'left' else 'left')
            if snapshot.exists():
                shutil.rmtree(snapshot)
            snapshot.mkdir()
            for path in {relative for claim in claims for relative, _ in claim.anchors}:
                target = snapshot / path
                if (work / path).is_file():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(work / path, target)
            previous = snapshot
            print(json.dumps({'rows': rows, 'diagnostics': diagnostics, 'phase': message['phase'], 'workspace': str(work),
                              'aux_diagnostic_calls': 0}), flush=True)


if __name__ == '__main__':
    main()
