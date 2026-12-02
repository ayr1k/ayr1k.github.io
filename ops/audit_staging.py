"""Read-only staging triage. Never restores, promotes, moves or deletes a tree."""
import argparse
import json
import re
from pathlib import Path
from types import SimpleNamespace

from amber_sync import PRODUCTS, SyncError, confined, digest, key
from retention import public, verified_tree


def classify(engine, stage):
    result = {'entry': stage.name}
    try:
        if not re.fullmatch(r'[0-9a-f]{32}', stage.name) or stage.is_symlink() or not stage.is_dir():
            return {**result, 'outcome': 'unrecognized_path'}
        receipt = stage / '_release.json'
        if receipt.is_symlink() or not receipt.is_file() or receipt.stat().st_size > 1024 * 1024:
            return {**result, 'outcome': 'receipt_missing_or_unsafe'}
        release = json.loads(receipt.read_text(encoding='utf-8'))
        product, version = release['product'], release['version']
        key(version)
        if product not in PRODUCTS or release['repo'] != PRODUCTS[product]:
            return {**result, 'outcome': 'unrecognized_release'}
        ident = product + '/' + version
        result['release'] = ident
        result['receipt_sha256'] = digest(receipt)
        row = engine.state['records'].get(ident)
        if (not row or row.get('product') != product or row.get('version') != version or
                row.get('release') != release or engine.state['observations'].get(ident) != release['identity']):
            return {**result, 'outcome': 'no_exact_state_match'}
        verified_tree(stage, release)
        destination = public(engine, row)
        if not destination.exists():
            return {**result, 'outcome': 'pending_without_public' if row['status']=='pending' else 'public_missing'}
        verified_tree(destination, release)
        outcomes = {'pending': 'pending_with_verified_public', 'ready': 'verified_duplicate'}
        return {**result, 'outcome': outcomes.get(row['status'], 'state_requires_review')}
    except (OSError, ValueError, KeyError, TypeError, SyncError):
        return {**result, 'outcome': 'inventory_requires_review'}


def audit(config):
    import fcntl
    root = Path(config['root'])
    if not root.is_absolute() or root.resolve(strict=True) != root:
        raise SyncError('UNSAFE_ROOT')
    lock = confined(root, 'private/run.lock')
    # Open an existing lock read-only. Do not initialize the mirror or recover it.
    with lock.open('rb') as lock_handle:
        try:
            fcntl.flock(lock_handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SyncError('ALREADY_RUNNING') from None
        state_path = confined(root, 'private/state.json')
        state = json.loads(state_path.read_text(encoding='utf-8'))
        if not isinstance(state, dict) or state.get('schema') != 1:
            raise SyncError('UNKNOWN_STATE_SCHEMA')
        engine = SimpleNamespace(root=root, state=state)
        staging = confined(root, 'private/staging')
        return {'state_sha256': digest(state_path),
                'entries': [classify(engine, item) for item in sorted(staging.iterdir())]}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True, type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(audit(json.loads(args.config.read_text(encoding='utf-8'))), sort_keys=True))
    except (OSError, ValueError, KeyError, TypeError, SyncError) as error:
        print(json.dumps({'event': 'staging_audit_blocked',
                          'code': str(error) if isinstance(error, SyncError) else type(error).__name__}))
        raise SystemExit(1)
