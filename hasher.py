import os
import hashlib
from typing import List, Tuple, Dict
from config import Config

class Hasher:
    def __init__(self, excluded_patterns=None):
        self.excluded_patterns = excluded_patterns or Config.EXCLUDED_PATTERNS

    def is_excluded(self, relative_path: str, filename: str) -> bool:
        """Determines if a file or directory should be ignored during fingerprint calculation."""
        # Check hidden files / system OS metadata files
        if filename.startswith("._") or filename in self.excluded_patterns:
            return True

        # Check path components against excluded patterns
        parts = relative_path.replace("\\", "/").split("/")
        for part in parts:
            if part in self.excluded_patterns or part.startswith("._"):
                return True
        return False

    def compute_file_hash(self, file_path: str) -> str:
        """Computes SHA-256 hash of an individual file's binary content."""
        sha256 = hashlib.sha256()
        with open(file_path, "rb") as f:
            while chunk := f.read(65536):  # 64KB chunking
                sha256.update(chunk)
        return sha256.hexdigest()

    def generate_folder_fingerprint(self, directory_path: str) -> Tuple[str, List[Dict[str, str]]]:
        """
        Recursively scans directory, computes SHA-256 for each file,
        sorts entries deterministically by relative path, and combines them
        into a master folder-level SHA-256 fingerprint.

        Returns:
            Tuple[master_folder_hash, file_manifest_list]
        """
        file_entries: List[Tuple[str, str]] = []  # List of (relative_path, file_hash)
        manifest: List[Dict[str, str]] = []

        abs_base_dir = os.path.abspath(directory_path)

        for root, dirs, files in os.walk(abs_base_dir):
            # Prune excluded directories in-place
            dirs[:] = [d for d in dirs if not self.is_excluded(os.path.relpath(os.path.join(root, d), abs_base_dir), d)]

            for filename in files:
                full_path = os.path.join(root, filename)
                rel_path = os.path.relpath(full_path, abs_base_dir)
                # Normalize relative path separators to forward slash for cross-platform consistency (Windows vs Linux)
                normalized_rel_path = rel_path.replace("\\", "/")

                if self.is_excluded(normalized_rel_path, filename):
                    continue

                file_hash = self.compute_file_hash(full_path)
                file_entries.append((normalized_rel_path, file_hash))

        # FR-6: Deterministic sorting alphabetically by relative path
        file_entries.sort(key=lambda item: item[0])

        # Compute master folder SHA-256 hash digest
        master_sha256 = hashlib.sha256()
        for rel_path, f_hash in file_entries:
            # Combine relative path + file binary content hash
            entry_line = f"{rel_path}:{f_hash}\n"
            master_sha256.update(entry_line.encode("utf-8"))
            manifest.append({
                "path": rel_path,
                "hash": f_hash
            })

        folder_fingerprint = master_sha256.hexdigest()
        return folder_fingerprint, manifest
