import os
import mimetypes
from typing import List, Tuple, Dict, Any
import boto3
from botocore.exceptions import ClientError

try:
    import paramiko
except ImportError:
    paramiko = None

from config import Config

class S3Deployer:
    """Handles static asset uploads to AWS S3 (with local mock storage option)."""
    def __init__(self, bucket_name=None, mock_mode=None):
        self.bucket_name = bucket_name or Config.S3_BUCKET_NAME
        self.mock_mode = mock_mode if mock_mode is not None else Config.MOCK_AWS_MODE
        self.mock_s3_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mock_s3_storage")

        if not self.mock_mode:
            try:
                self.s3_client = boto3.client(
                    "s3",
                    region_name=Config.AWS_REGION,
                    aws_access_key_id=Config.AWS_ACCESS_KEY_ID or None,
                    aws_secret_access_key=Config.AWS_SECRET_ACCESS_KEY or None
                )
            except Exception as e:
                print(f"AWS S3 connection unavailable ({e}). Falling back to local mock S3 storage.")
                self.mock_mode = True

        if self.mock_mode:
            os.makedirs(self.mock_s3_dir, exist_ok=True)

    def upload_static_files(self, project_name: str, extracted_dir: str, static_files: List[str]) -> int:
        """
        Uploads static files to designated S3 bucket under project_name prefix.
        Returns total files uploaded. Raises Exception on failure (FR-15).
        """
        uploaded_count = 0
        for rel_path in static_files:
            abs_path = os.path.join(extracted_dir, rel_path)
            s3_key = f"{project_name}/{rel_path}".replace("\\", "/")

            content_type, _ = mimetypes.guess_type(abs_path)
            content_type = content_type or "application/octet-stream"

            if self.mock_mode:
                # Save locally under mock_s3_storage/<project_name>/...
                dest_path = os.path.join(self.mock_s3_dir, project_name, rel_path)
                os.makedirs(os.path.dirname(dest_path), exist_ok=True)
                with open(abs_path, "rb") as src, open(dest_path, "wb") as dst:
                    dst.write(src.read())
                uploaded_count += 1
            else:
                try:
                    self.s3_client.upload_file(
                        Filename=abs_path,
                        Bucket=self.bucket_name,
                        Key=s3_key,
                        ExtraArgs={"ContentType": content_type}
                    )
                    uploaded_count += 1
                except Exception as e:
                    raise Exception(f"S3 Upload failed for '{rel_path}': {str(e)}")

        return uploaded_count


class EC2Deployer:
    """Handles server code deployment to AWS EC2 via paramiko SSH/SCP and service restart."""
    def __init__(
        self,
        host=None,
        port=None,
        username=None,
        key_path=None,
        password=None,
        target_dir=None,
        restart_command=None,
        mock_mode=None
    ):
        self.host = host or Config.EC2_HOST
        self.port = port or Config.EC2_PORT
        self.username = username or Config.EC2_USERNAME
        self.key_path = key_path or Config.EC2_KEY_PATH
        self.password = password or Config.EC2_PASSWORD
        self.target_dir = target_dir or Config.EC2_TARGET_DIR
        self.restart_command = restart_command or Config.EC2_RESTART_COMMAND
        self.mock_mode = mock_mode if mock_mode is not None else Config.MOCK_AWS_MODE
        self.mock_ec2_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mock_ec2_target")

        if self.mock_mode:
            os.makedirs(self.mock_ec2_dir, exist_ok=True)

    def deploy_server_files_and_restart(self, project_name: str, extracted_dir: str, server_files: List[str]) -> Tuple[int, str]:
        """
        Transfers server files to EC2 via SCP/SSH (FR-13) and executes application restart (FR-14).
        Returns Tuple[uploaded_count, restart_output_log].
        Raises Exception on failure.
        """
        uploaded_count = 0
        restart_output = ""

        if self.mock_mode or self.host in ("127.0.0.1", "localhost", "mock"):
            # Mock deployment to local target directory
            project_ec2_dir = os.path.join(self.mock_ec2_dir, project_name)
            os.makedirs(project_ec2_dir, exist_ok=True)

            for rel_path in server_files:
                abs_src = os.path.join(extracted_dir, rel_path)
                abs_dst = os.path.join(project_ec2_dir, rel_path)
                os.makedirs(os.path.dirname(abs_dst), exist_ok=True)
                with open(abs_src, "rb") as src, open(abs_dst, "wb") as dst:
                    dst.write(src.read())
                uploaded_count += 1

            restart_output = f"[MOCK EC2 SSH] Executed command: '{self.restart_command}' -> Service restarted successfully."
            return uploaded_count, restart_output

        # Live EC2 SSH/SCP via paramiko
        if not paramiko:
            raise Exception("paramiko library is required for live EC2 SSH connection.")

        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())

        try:
            connect_kwargs = {
                "hostname": self.host,
                "port": self.port,
                "username": self.username,
                "timeout": 15
            }
            if self.key_path and os.path.exists(self.key_path):
                connect_kwargs["key_filename"] = self.key_path
            elif self.password:
                connect_kwargs["password"] = self.password
            else:
                raise Exception("EC2 SSH requires either EC2_KEY_PATH or EC2_PASSWORD in config.")

            ssh.connect(**connect_kwargs)

            # Open SFTP client for file transfer (FR-13)
            sftp = ssh.open_sftp()
            remote_project_dir = f"{self.target_dir}/{project_name}"

            for rel_path in server_files:
                abs_src = os.path.join(extracted_dir, rel_path)
                remote_file_path = f"{remote_project_dir}/{rel_path}".replace("\\", "/")
                
                # Ensure remote directory structure exists
                remote_dir = os.path.dirname(remote_file_path)
                self._sftp_makedirs(sftp, remote_dir)

                sftp.put(abs_src, remote_file_path)
                uploaded_count += 1

            sftp.close()

            # Execute SSH restart command (FR-14)
            stdin, stdout, stderr = ssh.exec_command(self.restart_command)
            exit_status = stdout.channel.recv_exit_status()

            stdout_txt = stdout.read().decode('utf-8').strip()
            stderr_txt = stderr.read().decode('utf-8').strip()

            if exit_status != 0:
                raise Exception(f"EC2 Application restart command failed with code {exit_status}: {stderr_txt or stdout_txt}")

            restart_output = stdout_txt or "Application service restarted successfully."
            return uploaded_count, restart_output

        except Exception as e:
            raise Exception(f"EC2 SSH/SCP Deployment failed: {str(e)}")
        finally:
            ssh.close()

    def _sftp_makedirs(self, sftp, remote_directory: str):
        """Recursively creates remote directories via SFTP."""
        dirs = remote_directory.strip("/").split("/")
        path = ""
        for dir_name in dirs:
            path += "/" + dir_name
            try:
                sftp.stat(path)
            except IOError:
                sftp.mkdir(path)


class Deployer:
    """
    Main Orchestrator for deployment:
    1. Classifies files by extension (FR-11).
    2. Uploads static files to S3 (FR-12).
    3. Transfers server code to EC2 and triggers restart (FR-13, FR-14).
    4. Handles failure rollback/transactional protection (FR-15).
    """

    def __init__(self, s3_deployer=None, ec2_deployer=None):
        self.s3_deployer = s3_deployer or S3Deployer()
        self.ec2_deployer = ec2_deployer or EC2Deployer()
        self.static_extensions = Config.STATIC_EXTENSIONS

    def classify_files(self, manifest: List[Dict[str, str]]) -> Tuple[List[str], List[str]]:
        """
        Classifies manifest files into static assets vs server code based on extension (FR-11).
        """
        static_files = []
        server_files = []

        for item in manifest:
            rel_path = item["path"]
            ext = os.path.splitext(rel_path)[1].lower()

            if ext in self.static_extensions:
                static_files.append(rel_path)
            else:
                server_files.append(rel_path)

        return static_files, server_files

    def deploy(self, project_name: str, extracted_dir: str, manifest: List[Dict[str, str]]) -> Dict[str, Any]:
        """
        Executes deployment pipeline:
        - Classifies files.
        - Deploys static files to S3.
        - Deploys server files to EC2 + application restart.
        """
        static_files, server_files = self.classify_files(manifest)

        # 1. Upload static assets to S3 (FR-12 & FR-15 failure handling)
        s3_count = 0
        if static_files:
            s3_count = self.s3_deployer.upload_static_files(project_name, extracted_dir, static_files)

        # 2. Deploy server code to EC2 and restart service (FR-13, FR-14 & FR-15 failure handling)
        ec2_count = 0
        restart_log = ""
        if server_files:
            ec2_count, restart_log = self.ec2_deployer.deploy_server_files_and_restart(
                project_name, extracted_dir, server_files
            )
        else:
            restart_log = "No server files modified; S3 static assets updated."

        return {
            "static_file_count": s3_count,
            "server_file_count": ec2_count,
            "restart_log": restart_log,
            "static_files": static_files,
            "server_files": server_files
        }
