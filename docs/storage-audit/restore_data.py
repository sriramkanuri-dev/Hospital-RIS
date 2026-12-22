#!/usr/bin/env python3
"""
MAHDRL/CNNP Data Restoration Script
====================================
Restores compressed (.gz) experiment data and reconstructs duplicate file paths.

Usage:
    # Dry-run: show what would be restored
    python restore_data.py --dry-run

    # Restore a single compressed file
    python restore_data.py --file outputs/final-research/.../patients.jsonl.gz

    # Restore an entire experiment directory
    python restore_data.py --dir outputs/final-research/sequential-completion-20261220T145802Z/

    # Restore all duplicate paths for a directory
    python restore_data.py --duplicates --dir outputs/guided-experiments-10000/

    # Restore everything (full project data)
    python restore_data.py --all

    # Verify compressed files without restoring
    python restore_data.py --verify

    # Verify a specific file
    python restore_data.py --verify --file outputs/.../patients.jsonl.gz

Cross-platform: works on Windows, Linux (pearOS), macOS.
"""
import argparse
import gzip
import hashlib
import json
import os
import shutil
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
# PROJECT_ROOT is the CNNP directory (parent of PROJECT/)
# Manifest paths start with "PROJECT/..." so we join from CNNP root
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, '..', '..', '..'))

COMPRESSION_MANIFEST = os.path.join(SCRIPT_DIR, 'compression_manifest.json')
DUPLICATE_MANIFEST = os.path.join(SCRIPT_DIR, 'duplicate_restoration_manifest.json')


def load_manifest(path):
    if not os.path.exists(path):
        print(f"Warning: manifest not found: {path}")
        return []
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def stream_decompress(gz_path, out_path):
    """Decompress a gzip file using streaming reads (low memory)."""
    with gzip.open(gz_path, 'rb') as fin, open(out_path, 'wb') as fout:
        while b := fin.read(8 << 20):
            fout.write(b)


def stream_hash(filepath):
    """Compute SHA-256 of a file using streaming reads."""
    m = hashlib.sha256()
    sz = 0
    with open(filepath, 'rb') as f:
        while b := f.read(8 << 20):
            m.update(b)
            sz += len(b)
    return m.hexdigest(), sz


def restore_compressed(entry, dry_run=False, verify_only=False):
    """Restore a single compressed file. Returns (success, message)."""
    gz_rel = entry['compressed_path']
    orig_rel = entry['original_path']
    gz_path = os.path.join(PROJECT_ROOT, gz_rel)
    orig_path = os.path.join(PROJECT_ROOT, orig_rel)
    expected_hash = entry['original_sha256']
    expected_size = entry['original_size']

    if not os.path.exists(gz_path):
        return False, f"Compressed file not found: {gz_rel}"

    if os.path.exists(orig_path) and not verify_only:
        return True, f"Already restored: {orig_rel}"

    if verify_only:
        # Verify by decompressing to memory and checking hash
        m = hashlib.sha256()
        sz = 0
        try:
            with gzip.open(gz_path, 'rb') as f:
                while b := f.read(8 << 20):
                    m.update(b)
                    sz += len(b)
        except Exception as e:
            return False, f"Decompression error: {gz_rel}: {e}"

        if m.hexdigest() != expected_hash:
            return False, f"Hash mismatch: {gz_rel} (expected {expected_hash[:16]})"
        if sz != expected_size:
            return False, f"Size mismatch: {gz_rel} (expected {expected_size}, got {sz})"
        return True, f"Verified OK: {gz_rel} ({sz:,} bytes, SHA-256 match)"

    if dry_run:
        ratio = entry.get('ratio', '?')
        return True, f"Would restore: {orig_rel} ({expected_size:,} bytes, {ratio}x)"

    # Actual restoration
    os.makedirs(os.path.dirname(orig_path), exist_ok=True)
    try:
        stream_decompress(gz_path, orig_path)
    except Exception as e:
        # Clean up partial file
        if os.path.exists(orig_path):
            os.remove(orig_path)
        return False, f"Decompression failed: {gz_rel}: {e}"

    # Verify restored file
    actual_hash, actual_size = stream_hash(orig_path)
    if actual_hash != expected_hash or actual_size != expected_size:
        os.remove(orig_path)
        return False, f"Verification failed after restore: {orig_rel}"

    return True, f"Restored: {orig_rel} ({actual_size:,} bytes)"


def restore_duplicate(entry, dry_run=False):
    """Restore a duplicate file by copying from canonical path. Returns (success, message)."""
    del_rel = entry['deleted_path']
    canon_rel = entry['canonical_path']
    del_path = os.path.join(PROJECT_ROOT, del_rel)
    canon_path = os.path.join(PROJECT_ROOT, canon_rel)

    if os.path.exists(del_path):
        return True, f"Already exists: {del_rel}"

    # Check if canonical exists (might be compressed now)
    if not os.path.exists(canon_path):
        # Try compressed version
        gz_canon = canon_path + '.gz'
        if os.path.exists(gz_canon):
            if dry_run:
                return True, f"Would restore duplicate (from compressed canonical): {del_rel}"
            # Decompress canonical first, then copy
            os.makedirs(os.path.dirname(del_path), exist_ok=True)
            stream_decompress(gz_canon, del_path)
            # Verify
            actual_hash, _ = stream_hash(del_path)
            if actual_hash != entry['sha256']:
                os.remove(del_path)
                return False, f"Hash mismatch after restore from compressed: {del_rel}"
            return True, f"Restored duplicate from compressed: {del_rel}"
        return False, f"Canonical file not found: {canon_rel}"

    if dry_run:
        return True, f"Would copy: {canon_rel} -> {del_rel} ({entry['size']:,} bytes)"

    os.makedirs(os.path.dirname(del_path), exist_ok=True)
    shutil.copy2(canon_path, del_path)

    actual_hash, _ = stream_hash(del_path)
    if actual_hash != entry['sha256']:
        os.remove(del_path)
        return False, f"Hash mismatch after copy: {del_rel}"

    return True, f"Restored duplicate: {del_rel} ({entry['size']:,} bytes)"


def main():
    parser = argparse.ArgumentParser(description='MAHDRL/CNNP Data Restoration')
    parser.add_argument('--dry-run', action='store_true', help='Show what would be done')
    parser.add_argument('--verify', action='store_true', help='Verify compressed files')
    parser.add_argument('--file', help='Restore a specific file (relative to PROJECT/)')
    parser.add_argument('--dir', help='Restore all files in a directory')
    parser.add_argument('--duplicates', action='store_true', help='Also restore duplicate paths')
    parser.add_argument('--all', action='store_true', help='Restore all compressed and duplicate files')
    args = parser.parse_args()

    comp_manifest = load_manifest(COMPRESSION_MANIFEST)
    dup_manifest = load_manifest(DUPLICATE_MANIFEST)

    if not comp_manifest and not dup_manifest:
        print("No manifests found. Nothing to restore.")
        return 1

    # Filter entries
    comp_entries = comp_manifest
    dup_entries = dup_manifest if (args.duplicates or args.all) else []

    if args.file:
        target = args.file.replace('\\', '/')
        comp_entries = [e for e in comp_manifest
                        if target in e['compressed_path'] or target in e['original_path']]
        dup_entries = [e for e in dup_manifest if target in e['deleted_path']] if args.duplicates else []

    if args.dir:
        target_dir = args.dir.replace('\\', '/')
        comp_entries = [e for e in comp_manifest if e['original_path'].startswith(target_dir) or
                        ('PROJECT/' + target_dir) in e['original_path']]
        dup_entries = [e for e in dup_manifest if e['deleted_path'].startswith(target_dir) or
                       ('PROJECT/' + target_dir) in e['deleted_path']] if (args.duplicates or args.all) else []

    if not args.all and not args.file and not args.dir and not args.verify:
        parser.print_help()
        return 0

    # Execute
    ok = 0
    fail = 0
    total_bytes = 0

    print(f"{'Verifying' if args.verify else 'Restoring'} {len(comp_entries)} compressed files...")
    for entry in comp_entries:
        success, msg = restore_compressed(entry, dry_run=args.dry_run, verify_only=args.verify)
        if success:
            ok += 1
            total_bytes += entry['original_size']
        else:
            fail += 1
        if args.dry_run or args.verify or not success:
            print(f"  {msg}")

    if dup_entries:
        print(f"\nRestoring {len(dup_entries)} duplicate paths...")
        for entry in dup_entries:
            success, msg = restore_duplicate(entry, dry_run=args.dry_run)
            if success:
                ok += 1
                total_bytes += entry['size']
            else:
                fail += 1
            if args.dry_run or not success:
                print(f"  {msg}")

    print(f"\nSummary: {ok} OK, {fail} failed, {total_bytes/1e9:.2f} GB {'would be ' if args.dry_run else ''}restored")
    return 0 if fail == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
