# Hash-Based Auto-Deploy System

A web-based automated deployment utility that computes deterministic folder-level SHA-256 fingerprints to detect changes in uploaded project archives. If an uploaded project's content has not changed since its last deployment, the system skips deployment entirely. If new changes are detected, it automatically splits static assets to AWS S3 and transfers server code to AWS EC2 via SSH/SCP (`paramiko`), followed by an application service restart.

---

## Key Features & SRS Requirements Compliance

- **Deterministic SHA-256 Fingerprinting (FR-5, FR-6, FR-7)**: Computes binary SHA-256 hashes of all individual files, sorts relative paths deterministically, excludes OS metadata (`.DS_Store`, `__MACOSX`, `.git`), and produces a combined folder-level digest.
- **Change Detection & Zero-Redundancy Deployment (FR-8, FR-9, FR-10)**: Queries past deployment history in AWS DynamoDB (scoped per project name). Skips deployment if fingerprint matches prior deployment record.
- **Static vs Server Asset Classification (FR-11, FR-12, FR-13)**: Automatically routes static assets (`.html`, `.css`, `.js`, images, fonts, `.json`) to AWS S3 and server code (`.py`, `.sh`, backend scripts) to AWS EC2 via SCP/SSH.
- **Remote Application Restart (FR-14)**: Triggers service restart commands on EC2 via SSH (`paramiko`).
- **Transactional Failure Safety (FR-15)**: Halts on S3 or EC2 failure without recording partial/failed deployments as successful in DynamoDB.
- **Deployment History Logging & Viewer (FR-16, FR-17, FR-19)**: Logs deployment records (`project_name`, `folder_hash`, `timestamp`, `status`, `static_file_count`, `server_file_count`) to DynamoDB and displays project history timelines.
- **Security & Zip-Slip Protection (Section 5.3)**: Validates zip file contents and path bounds to prevent zip-slip path traversal attacks.
- **Usability & Modern UI (Section 5.6 & 4.1)**: Single-page Flask web application featuring a modern glassmorphic interface with real-time status cards (Deployed ✅, Skipped ⏭, Failed ❌), project selector, and interactive file drag-and-drop zone.
- **Out-Of-The-Box Local Testing Mode**: Includes a toggleable `MOCK_AWS_MODE` so developers can run and test the complete system locally without requiring live AWS infrastructure.

---

## Architecture & Module Structure

```
Hash based auto deploy system/
├── app.py                   # Flask Web Server & API Endpoints (/api/deploy, /api/projects, /api/config)
├── config.py                # System settings, extension mapping, environment variables
├── upload_handler.py        # Zip archive validation, isolated extraction, Zip-Slip security
├── hasher.py                # Deterministic SHA-256 binary file & folder fingerprint generator
├── deployer.py              # S3 static uploader, EC2 SSH/SCP uploader, service restart orchestrator
├── history_store.py         # DynamoDB interface (with local SQLite fallback for mock testing)
├── generate_sample_zip.py   # CLI tool to generate test zip archives (sample_v1.zip, sample_v2.zip)
├── requirements.txt         # Dependencies (Flask, boto3, paramiko, python-dotenv, pytest)
├── .env.example             # Template for AWS & EC2 credentials
├── .env                     # Local configuration file
├── templates/
│   └── index.html           # Web UI template
├── static/
│   ├── css/style.css        # Modern glassmorphic dark mode styling
│   └── js/main.js           # Frontend controller & AJAX submission
└── tests/
    └── test_system.py       # Pytest unit & integration test suite
```

---

## Setup & Local Run Instructions

### 1. Install Dependencies

Ensure Python 3.9+ is installed, then install required Python packages:

```bash
pip install -r requirements.txt
```

### 2. Run the Sample Zip Generator

Generate sample test archives (`sample_project_v1.zip` and `sample_project_v2.zip`):

```bash
python generate_sample_zip.py
```

### 3. Run the System Test Suite

Execute `pytest` to run automated verification:

```bash
python -m pytest tests/
```

### 4. Launch the Web Application

Start the Flask application server:

```bash
python app.py
```

Open your browser and navigate to `http://127.0.0.1:5000`.

---

## Configuring Live AWS Infrastructure (Optional)

To connect to live AWS S3, DynamoDB, and EC2 instances:

1. Edit `.env` and set:
   ```env
   MOCK_AWS_MODE=False
   AWS_REGION=us-east-1
   AWS_ACCESS_KEY_ID=your_access_key
   AWS_SECRET_ACCESS_KEY=your_secret_key
   S3_BUCKET_NAME=your-static-bucket-name
   DYNAMODB_TABLE_NAME=AutoDeployHistory
   
   EC2_HOST=12.34.56.78
   EC2_PORT=22
   EC2_USERNAME=ubuntu
   EC2_KEY_PATH=/path/to/key.pem
   EC2_TARGET_DIR=/var/www/myapp
   EC2_RESTART_COMMAND=sudo systemctl restart myapp
   ```
2. Ensure the DynamoDB table exists with Partition Key `project_name` (String) and Sort Key `folder_hash` (String).

---

## Verification & Walkthrough Flow

1. Open `http://127.0.0.1:5000` in your browser.
2. Click **New Project** and enter `my-demo-app`.
3. Drag & drop `sample_project_v1.zip` into the dropzone and click **Analyze & Deploy**.
   - Result: **✅ Deployed successfully** (Generates SHA-256 fingerprint, deploys static assets to S3 and server code to EC2).
4. Re-upload `sample_project_v1.zip` under project `my-demo-app`.
   - Result: **⏭ Skipped — no changes detected** (Fingerprint matches prior record, skipping deployment).
5. Drag & drop `sample_project_v2.zip` under project `my-demo-app`.
   - Result: **✅ Deployed successfully** (Detects content changes, generates new fingerprint, executes deployment).
6. Check the **Deployment History** section on the right to inspect past deployment timelines and file manifests.
