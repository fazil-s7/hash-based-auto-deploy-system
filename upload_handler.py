import os
import shutil
import tempfile
import zipfile
from config import Config

class UploadValidationError(Exception):
    """Raised when uploaded file fails validation (not a zip, size exceeded, etc.)."""
    pass

class ZipSlipError(Exception):
    """Raised when a zip entry contains malicious path traversal attempt."""
    pass

class UploadHandler:
    def __init__(self, max_size_mb=None, tmp_base_dir=None):
        self.max_size_mb = max_size_mb or Config.MAX_UPLOAD_SIZE_MB
        self.max_size_bytes = self.max_size_mb * 1024 * 1024
        self.tmp_base_dir = tmp_base_dir or Config.UPLOAD_TMP_DIR
        
        # Ensure temporary base directory exists
        os.makedirs(self.tmp_base_dir, exist_ok=True)

    def validate_zip_stream(self, file_storage):
        """
        Validates file size and structure before extraction.
        file_storage can be a Flask FileStorage object or a file-like object / path.
        """
        if not file_storage or not getattr(file_storage, "filename", None):
            raise UploadValidationError("No file uploaded. Please select a valid .zip archive.")

        filename = file_storage.filename.lower()
        if not filename.endswith(".zip"):
            raise UploadValidationError(f"Invalid file type '{file_storage.filename}'. Only .zip archives are allowed.")

        # Check content size if stream supports seek
        file_storage.seek(0, os.SEEK_END)
        size = file_storage.tell()
        file_storage.seek(0)

        if size == 0:
            raise UploadValidationError("Uploaded file is empty (0 bytes).")

        if size > self.max_size_bytes:
            raise UploadValidationError(
                f"File size ({size / (1024*1024):.2f} MB) exceeds maximum allowed limit of {self.max_size_mb} MB."
            )

    def process_and_extract(self, file_storage) -> str:
        """
        Validates the zip file, creates an isolated temporary directory,
        extracts contents safely with Zip-Slip protection, and returns extraction directory path.
        """
        self.validate_zip_stream(file_storage)

        # Create isolated temporary directory per upload (FR-4)
        target_dir = tempfile.mkdtemp(prefix="deploy_extract_", dir=self.tmp_base_dir)
        target_dir_abs = os.path.abspath(target_dir)

        try:
            with zipfile.ZipFile(file_storage, 'r') as zip_ref:
                # Test zip integrity
                bad_file = zip_ref.testzip()
                if bad_file:
                    raise UploadValidationError(f"Corrupted zip file: member '{bad_file}' failed CRC check.")

                # Zip-Slip / Path Traversal Validation (Section 5.3)
                for member in zip_ref.infolist():
                    extracted_path = os.path.abspath(os.path.join(target_dir_abs, member.filename))
                    if not extracted_path.startswith(target_dir_abs + os.sep) and extracted_path != target_dir_abs:
                        raise ZipSlipError(
                            f"Security Violation: Path traversal detected in zip member '{member.filename}'."
                        )

                # Safe extraction
                zip_ref.extractall(target_dir_abs)
                
            return target_dir_abs

        except Exception as e:
            # Clean up working directory on failure
            self.cleanup(target_dir_abs)
            if isinstance(e, (UploadValidationError, ZipSlipError)):
                raise
            raise UploadValidationError(f"Failed to extract zip archive: {str(e)}")

    @staticmethod
    def cleanup(dir_path: str):
        """Cleans up temporary directory after execution (FR reliability)."""
        if dir_path and os.path.exists(dir_path):
            try:
                shutil.rmtree(dir_path, ignore_errors=True)
            except Exception as e:
                print(f"Warning: Failed to clean up temporary directory '{dir_path}': {e}")
