import os

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

class Config:
    # AWS Configuration
    AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
    AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID", "")
    AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY", "")
    S3_BUCKET_NAME = os.getenv("S3_BUCKET_NAME", "auto-deploy-static-assets")
    DYNAMODB_TABLE_NAME = os.getenv("DYNAMODB_TABLE_NAME", "AutoDeployHistory")

    # EC2 SSH/SCP Configuration
    EC2_HOST = os.getenv("EC2_HOST", "127.0.0.1")
    EC2_PORT = int(os.getenv("EC2_PORT", 22))
    EC2_USERNAME = os.getenv("EC2_USERNAME", "ubuntu")
    EC2_KEY_PATH = os.getenv("EC2_KEY_PATH", "")
    EC2_PASSWORD = os.getenv("EC2_PASSWORD", "")
    EC2_TARGET_DIR = os.getenv("EC2_TARGET_DIR", "/var/www/myapp")
    EC2_RESTART_COMMAND = os.getenv("EC2_RESTART_COMMAND", "sudo systemctl restart myapp")

    # Upload Security & Limits
    MAX_UPLOAD_SIZE_MB = int(os.getenv("MAX_UPLOAD_SIZE_MB", 50))
    MAX_CONTENT_LENGTH = MAX_UPLOAD_SIZE_MB * 1024 * 1024  # Bytes limit for Flask
    UPLOAD_TMP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tmp_uploads")

    # Extension Classification Rules (FR-11)
    STATIC_EXTENSIONS = {
        ".html", ".htm", ".css", ".js",
        ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico", ".webp",
        ".woff", ".woff2", ".ttf", ".eot",
        ".map", ".json"
    }

    # Files & directories excluded from hashing & deployment (FR-7)
    EXCLUDED_PATTERNS = {
        ".DS_Store", "__MACOSX", ".git", ".gitignore",
        "Thumbs.db", ".idea", ".vscode", "__pycache__"
    }

    # Flask App Settings
    SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "dev-key-hash-deploy-system")
    FLASK_PORT = int(os.getenv("FLASK_PORT", 5000))

    # Operational Mode (Mock mode for local execution when AWS is not provisioned)
    MOCK_AWS_MODE = os.getenv("MOCK_AWS_MODE", "True").lower() in ("true", "1", "yes")

    @classmethod
    def get_aws_status(cls):
        """Returns diagnostic metadata on cloud connectivity status."""
        has_credentials = bool(cls.AWS_ACCESS_KEY_ID and cls.AWS_SECRET_ACCESS_KEY)
        return {
            "mock_mode": cls.MOCK_AWS_MODE,
            "has_credentials": has_credentials,
            "s3_bucket": cls.S3_BUCKET_NAME,
            "dynamodb_table": cls.DYNAMODB_TABLE_NAME,
            "ec2_host": cls.EC2_HOST,
            "ec2_target_dir": cls.EC2_TARGET_DIR
        }
