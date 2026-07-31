import unittest
import os
import shutil
import tempfile
import zipfile
from upload_handler import UploadHandler, UploadValidationError, ZipSlipError
from hasher import Hasher
from history_store import HistoryStore
from deployer import Deployer

class TestAutoDeploySystem(unittest.TestCase):
    def setUp(self):
        self.temp_working_dir = tempfile.mkdtemp(prefix="test_deploy_")

    def tearDown(self):
        shutil.rmtree(self.temp_working_dir, ignore_errors=True)

    def test_hasher_determinism(self):
        """FR-6: Verify folder fingerprinting is deterministic."""
        hasher = Hasher()
        os.makedirs(os.path.join(self.temp_working_dir, "css"), exist_ok=True)
        with open(os.path.join(self.temp_working_dir, "index.html"), "w") as f:
            f.write("<h1>Hello World</h1>")
        with open(os.path.join(self.temp_working_dir, "css", "style.css"), "w") as f:
            f.write("body { color: red; }")

        hash1, manifest1 = hasher.generate_folder_fingerprint(self.temp_working_dir)
        hash2, manifest2 = hasher.generate_folder_fingerprint(self.temp_working_dir)

        self.assertEqual(hash1, hash2, "Identical folder structure must produce identical SHA-256 fingerprint.")
        self.assertEqual(len(manifest1), 2)

    def test_hasher_change_detection(self):
        """FR-6: Modifying file content must change SHA-256 fingerprint."""
        hasher = Hasher()
        file_path = os.path.join(self.temp_working_dir, "app.py")
        with open(file_path, "w") as f:
            f.write("print('v1')")

        hash1, _ = hasher.generate_folder_fingerprint(self.temp_working_dir)

        with open(file_path, "w") as f:
            f.write("print('v2')")

        hash2, _ = hasher.generate_folder_fingerprint(self.temp_working_dir)

        self.assertNotEqual(hash1, hash2, "Content change must produce a different SHA-256 fingerprint.")

    def test_hasher_system_exclusions(self):
        """FR-7: System/hidden files (.DS_Store) must be ignored."""
        hasher = Hasher()
        with open(os.path.join(self.temp_working_dir, "index.html"), "w") as f:
            f.write("<h1>App</h1>")

        hash1, manifest1 = hasher.generate_folder_fingerprint(self.temp_working_dir)

        with open(os.path.join(self.temp_working_dir, ".DS_Store"), "w") as f:
            f.write("junk data")

        hash2, manifest2 = hasher.generate_folder_fingerprint(self.temp_working_dir)

        self.assertEqual(hash1, hash2, "Hidden system files (.DS_Store) must be excluded from hashing.")
        self.assertEqual(len(manifest2), 1)

    def test_zip_slip_security_prevention(self):
        """Section 5.3 Security: Prevent path traversal attacks inside zip files."""
        handler = UploadHandler(tmp_base_dir=self.temp_working_dir)
        malicious_zip_path = os.path.join(self.temp_working_dir, "malicious.zip")
        
        with zipfile.ZipFile(malicious_zip_path, "w") as zf:
            zf.writestr("../../etc/passwd", "malicious payload")

        class DummyFileStorage:
            def __init__(self, path):
                self.filename = "malicious.zip"
                self.path = path
                self.file = open(path, "rb")
            def read(self, *args): return self.file.read(*args)
            def seek(self, *args): return self.file.seek(*args)
            def tell(self): return self.file.tell()
            def seekable(self): return self.file.seekable()

        dummy = DummyFileStorage(malicious_zip_path)

        with self.assertRaises(ZipSlipError):
            handler.process_and_extract(dummy)

        dummy.file.close()

    def test_file_classification(self):
        """FR-11: Classify static assets vs server code."""
        deployer = Deployer()
        manifest = [
            {"path": "index.html", "hash": "123"},
            {"path": "css/style.css", "hash": "456"},
            {"path": "js/app.js", "hash": "789"},
            {"path": "server.py", "hash": "abc"},
            {"path": "config.json", "hash": "def"}
        ]

        static_files, server_files = deployer.classify_files(manifest)

        self.assertIn("index.html", static_files)
        self.assertIn("css/style.css", static_files)
        self.assertIn("js/app.js", static_files)
        self.assertIn("config.json", static_files)
        self.assertIn("server.py", server_files)

    def test_history_store_and_change_detection(self):
        """FR-8, FR-9: Verify deployment history lookup and duplicate hash detection."""
        test_db = os.path.join(self.temp_working_dir, "test_history.db")
        history_store = HistoryStore(mock_mode=True, sqlite_path=test_db)
        project_name = "test-project-alpha"
        fake_hash = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

        self.assertIsNone(history_store.get_deployment_by_hash(project_name, fake_hash))

        history_store.record_deployment(
            project_name=project_name,
            folder_hash=fake_hash,
            status="SUCCESS",
            static_file_count=3,
            server_file_count=2
        )

        record = history_store.get_deployment_by_hash(project_name, fake_hash)
        self.assertIsNotNone(record)
        self.assertEqual(record["folder_hash"], fake_hash)
        self.assertEqual(record["static_file_count"], 3)

if __name__ == "__main__":
    unittest.main()
