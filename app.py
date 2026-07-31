import os
from flask import Flask, render_template, request, jsonify
from config import Config
from upload_handler import UploadHandler, UploadValidationError, ZipSlipError
from hasher import Hasher
from history_store import HistoryStore
from deployer import Deployer

app = Flask(__name__)
app.config.from_object(Config)

# Initialize core system services
upload_handler = UploadHandler()
hasher = Hasher()
history_store = HistoryStore()
deployer = Deployer()

@app.route("/")
def index():
    """Renders the main dashboard and auto-deploy web form."""
    return render_template("index.html")

@app.route("/api/config", methods=["GET"])
def get_system_config():
    """Returns system status metadata and active deployment configuration."""
    return jsonify({
        "status": "online",
        "aws": Config.get_aws_status(),
        "max_upload_size_mb": Config.MAX_UPLOAD_SIZE_MB,
        "static_extensions": list(Config.STATIC_EXTENSIONS)
    })

@app.route("/api/projects", methods=["GET"])
def list_projects():
    """Returns all known projects and their latest deployment status (FR-19)."""
    try:
        projects = history_store.get_all_projects()
        return jsonify({"success": True, "projects": projects})
    except Exception as e:
        return jsonify({"success": False, "error": f"Failed to fetch project list: {str(e)}"}), 500

@app.route("/api/projects/<project_name>/history", methods=["GET"])
def get_project_history(project_name):
    """Returns deployment history for a specific project (FR-17)."""
    try:
        history = history_store.get_project_history(project_name, limit=50)
        return jsonify({"success": True, "project_name": project_name, "history": history})
    except Exception as e:
        return jsonify({"success": False, "error": f"Failed to fetch history for '{project_name}': {str(e)}"}), 500

@app.route("/api/deploy", methods=["POST"])
def handle_deploy():
    """
    Main auto-deployment endpoint handling:
    1. Zip upload & extraction in isolated temp folder (FR-1, FR-2, FR-3, FR-4, Zip-Slip check).
    2. Deterministic fingerprint hashing (SHA-256) (FR-5, FR-6, FR-7).
    3. Change detection lookup in DynamoDB (FR-8).
    4. Conditional skip vs deployment execution (FR-9, FR-10, FR-11, FR-12, FR-13, FR-14, FR-15).
    5. DynamoDB logging (FR-16).
    6. Structured status output for user feedback (FR-18).
    """
    project_name = request.form.get("project_name", "").strip()
    if not project_name:
        return jsonify({
            "outcome": "FAILED",
            "message": "Project name is required. Please select or enter a valid project name."
        }), 400

    # Sanitize project name (alphanumeric, hyphens, underscores)
    safe_project_name = "".join([c if c.isalnum() or c in ("-", "_") else "_" for c in project_name])

    if "zip_file" not in request.files:
        return jsonify({
            "outcome": "FAILED",
            "message": "No file uploaded. Please select a .zip archive file to deploy."
        }), 400

    uploaded_file = request.files["zip_file"]
    extracted_dir = None

    try:
        # Step 1: Validate and extract zip safely (FR-1..FR-4, zip-slip protection)
        extracted_dir = upload_handler.process_and_extract(uploaded_file)

        # Step 2: Hashing & Fingerprint generation (FR-5..FR-7)
        folder_fingerprint, manifest = hasher.generate_folder_fingerprint(extracted_dir)

        if not manifest:
            return jsonify({
                "outcome": "FAILED",
                "message": "Uploaded zip archive contains no valid files (or all files were excluded system files)."
            }), 400

        # Step 3: Change detection lookup in DynamoDB (FR-8)
        existing_deploy = history_store.get_deployment_by_hash(safe_project_name, folder_fingerprint)

        # Step 4: Skip deployment if fingerprint exists (FR-9)
        if existing_deploy:
            return jsonify({
                "outcome": "SKIPPED",
                "message": f"No changes detected in '{safe_project_name}'. Folders and files match prior deployment.",
                "fingerprint": folder_fingerprint,
                "prior_deployment": {
                    "timestamp": existing_deploy.get("timestamp"),
                    "static_file_count": existing_deploy.get("static_file_count", 0),
                    "server_file_count": existing_deploy.get("server_file_count", 0)
                }
            })

        # Step 5: Proceed to deployment if fingerprint is new (FR-10..FR-14)
        deploy_result = deployer.deploy(safe_project_name, extracted_dir, manifest)

        # Step 6: Record deployment success in DynamoDB (FR-16)
        record = history_store.record_deployment(
            project_name=safe_project_name,
            folder_hash=folder_fingerprint,
            status="SUCCESS",
            static_file_count=deploy_result["static_file_count"],
            server_file_count=deploy_result["server_file_count"],
            file_manifest=manifest
        )

        # Step 7: Return deployment success outcome (FR-18)
        return jsonify({
            "outcome": "SUCCESS",
            "message": f"Successfully deployed project '{safe_project_name}'!",
            "fingerprint": folder_fingerprint,
            "timestamp": record["timestamp"],
            "static_file_count": deploy_result["static_file_count"],
            "server_file_count": deploy_result["server_file_count"],
            "restart_log": deploy_result["restart_log"]
        })

    except (UploadValidationError, ZipSlipError) as val_err:
        return jsonify({
            "outcome": "FAILED",
            "message": str(val_err)
        }), 400

    except Exception as sys_err:
        # User usability error translation (FR-18, 5.6 Usability)
        error_msg = str(sys_err)
        if "AccessDenied" in error_msg or "Bucket" in error_msg:
            friendly_err = f"AWS S3 Error: Access denied or storage bucket unavailable ({error_msg})"
        elif "SSH" in error_msg or "Authentication" in error_msg or "paramiko" in error_msg:
            friendly_err = f"EC2 Deployment Error: Unable to connect via SSH/SCP ({error_msg})"
        else:
            friendly_err = f"Deployment failed: {error_msg}"

        return jsonify({
            "outcome": "FAILED",
            "message": friendly_err
        }), 500

    finally:
        # Reliability cleanup of temporary extraction directory (Section 5.2)
        if extracted_dir:
            upload_handler.cleanup(extracted_dir)

if __name__ == "__main__":
    print(f"Starting Hash-Based Auto-Deploy System Flask Server on port {Config.FLASK_PORT}...")
    print(f"Operational Mode: {'[MOCK LOCAL MODE]' if Config.MOCK_AWS_MODE else '[LIVE AWS MODE]'}")
    app.run(host="0.0.0.0", port=Config.FLASK_PORT, debug=True)
