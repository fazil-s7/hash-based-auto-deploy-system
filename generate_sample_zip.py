import os
import zipfile
import tempfile
import shutil

def create_sample_zip(output_path: str, version: int = 1):
    """
    Creates a sample project zip file containing static files (HTML/CSS/JS)
    and server files (Python app scripts) for testing the auto-deploy system.
    """
    tmp_dir = tempfile.mkdtemp(prefix="sample_project_src_")
    
    try:
        # 1. Create static assets
        static_dir = os.path.join(tmp_dir, "static")
        os.makedirs(static_dir, exist_ok=True)
        
        index_html = f"""<!DOCTYPE html>
<html>
<head><title>Sample Web App v{version}</title></head>
<body>
    <h1>Welcome to Sample Project Version {version}!</h1>
    <p>This is a test static page deployed to S3.</p>
</body>
</html>"""
        with open(os.path.join(tmp_dir, "index.html"), "w") as f:
            f.write(index_html)
            
        style_css = f"body {{ background-color: {'#0f172a' if version == 1 else '#1e1b4b'}; color: #fff; }}"
        with open(os.path.join(static_dir, "style.css"), "w") as f:
            f.write(style_css)

        app_js = f"console.log('Sample App Version {version} Loaded!');"
        with open(os.path.join(static_dir, "app.js"), "w") as f:
            f.write(app_js)

        # 2. Create server code
        server_py = f"""# Server Backend Code Version {version}
def main():
    print("Executing server app version {version}")

if __name__ == "__main__":
    main()
"""
        with open(os.path.join(tmp_dir, "server.py"), "w") as f:
            f.write(server_py)

        # Zip contents
        with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zip_out:
            for root, _, files in os.walk(tmp_dir):
                for filename in files:
                    abs_filepath = os.path.join(root, filename)
                    rel_filepath = os.path.relpath(abs_filepath, tmp_dir)
                    zip_out.write(abs_filepath, rel_filepath)

        print(f"Generated sample zip v{version} -> '{output_path}'")
        return output_path

    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

if __name__ == "__main__":
    dest_v1 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_project_v1.zip")
    dest_v2 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_project_v2.zip")
    create_sample_zip(dest_v1, version=1)
    create_sample_zip(dest_v2, version=2)
