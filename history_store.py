import json
import os
import sqlite3
from datetime import datetime, timezone
from typing import Dict, List, Optional, Any

import boto3
from botocore.exceptions import ClientError
from config import Config

class HistoryStore:
    """
    Manages deployment history records in AWS DynamoDB (with local SQLite fallback for mock mode).
    DynamoDB Table Primary Key:
    - Partition Key: project_name (String)
    - Sort Key: folder_hash (String) or timestamp (String)
    """

    def __init__(self, table_name=None, mock_mode=None, sqlite_path=None):
        self.table_name = table_name or Config.DYNAMODB_TABLE_NAME
        self.mock_mode = mock_mode if mock_mode is not None else Config.MOCK_AWS_MODE
        self.db = None
        self.sqlite_path = sqlite_path or os.path.join(os.path.dirname(os.path.abspath(__file__)), "history_mock.db")

        if not self.mock_mode:
            try:
                dynamodb = boto3.resource(
                    "dynamodb",
                    region_name=Config.AWS_REGION,
                    aws_access_key_id=Config.AWS_ACCESS_KEY_ID or None,
                    aws_secret_access_key=Config.AWS_SECRET_ACCESS_KEY or None
                )
                self.table = dynamodb.Table(self.table_name)
                # Verify table exists or ping
                self.table.load()
            except Exception as e:
                print(f"AWS DynamoDB connection unavailable ({e}). Falling back to local SQLite history store.")
                self.mock_mode = True

        if self.mock_mode:
            self._init_sqlite()

    def _init_sqlite(self):
        """Initializes local SQLite database for mock mode testing."""
        conn = sqlite3.connect(self.sqlite_path)
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS deployment_history (
                project_name TEXT NOT NULL,
                folder_hash TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                status TEXT NOT NULL,
                static_file_count INTEGER DEFAULT 0,
                server_file_count INTEGER DEFAULT 0,
                file_manifest TEXT,
                PRIMARY KEY (project_name, folder_hash)
            )
        """)
        conn.commit()
        conn.close()

    def get_deployment_by_hash(self, project_name: str, folder_hash: str) -> Optional[Dict[str, Any]]:
        """
        Looks up a specific deployment record by project_name and folder_hash (FR-8).
        """
        if self.mock_mode:
            conn = sqlite3.connect(self.sqlite_path)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM deployment_history WHERE project_name = ? AND folder_hash = ? AND status = 'SUCCESS'",
                (project_name, folder_hash)
            )
            row = cursor.fetchone()
            conn.close()
            if row:
                res = dict(row)
                if res.get("file_manifest"):
                    try:
                        res["file_manifest"] = json.loads(res["file_manifest"])
                    except Exception:
                        pass
                return res
            return None
        else:
            try:
                response = self.table.get_item(
                    Key={
                        "project_name": project_name,
                        "folder_hash": folder_hash
                    }
                )
                item = response.get("Item")
                if item and item.get("status") == "SUCCESS":
                    return item
                return None
            except ClientError as e:
                print(f"DynamoDB lookup error: {e}")
                return None

    def record_deployment(
        self,
        project_name: str,
        folder_hash: str,
        status: str,
        static_file_count: int,
        server_file_count: int,
        file_manifest: Optional[List[Dict[str, str]]] = None
    ) -> Dict[str, Any]:
        """
        Logs successful or failed deployment record to DynamoDB / Mock DB (FR-16).
        """
        timestamp = datetime.now(timezone.utc).isoformat()
        manifest_json = json.dumps(file_manifest or [])

        record = {
            "project_name": project_name,
            "folder_hash": folder_hash,
            "timestamp": timestamp,
            "status": status,
            "static_file_count": static_file_count,
            "server_file_count": server_file_count,
            "file_manifest": file_manifest or []
        }

        if self.mock_mode:
            conn = sqlite3.connect(self.sqlite_path)
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT OR REPLACE INTO deployment_history 
                (project_name, folder_hash, timestamp, status, static_file_count, server_file_count, file_manifest)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (project_name, folder_hash, timestamp, status, static_file_count, server_file_count, manifest_json)
            )
            conn.commit()
            conn.close()
        else:
            try:
                item_data = {
                    "project_name": project_name,
                    "folder_hash": folder_hash,
                    "timestamp": timestamp,
                    "status": status,
                    "static_file_count": static_file_count,
                    "server_file_count": server_file_count,
                    "file_manifest": file_manifest or []
                }
                self.table.put_item(Item=item_data)
            except ClientError as e:
                print(f"Error recording deployment in DynamoDB: {e}")
                raise Exception(f"DynamoDB Error: {e.response['Error']['Message']}")

        return record

    def get_project_history(self, project_name: str, limit: int = 20) -> List[Dict[str, Any]]:
        """
        Queries and returns deployment history for a specific project (FR-17).
        """
        if self.mock_mode:
            conn = sqlite3.connect(self.sqlite_path)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM deployment_history WHERE project_name = ? ORDER BY timestamp DESC LIMIT ?",
                (project_name, limit)
            )
            rows = cursor.fetchall()
            conn.close()
            results = []
            for r in rows:
                item = dict(r)
                if item.get("file_manifest"):
                    try:
                        item["file_manifest"] = json.loads(item["file_manifest"])
                    except Exception:
                        pass
                results.append(item)
            return results
        else:
            try:
                response = self.table.query(
                    KeyConditionExpression="project_name = :pname",
                    ExpressionAttributeValues={":pname": project_name},
                    ScanIndexForward=False,
                    Limit=limit
                )
                return response.get("Items", [])
            except ClientError as e:
                print(f"DynamoDB query error: {e}")
                return []

    def get_all_projects(self) -> List[Dict[str, Any]]:
        """
        Returns all known projects and their latest deployment status (FR-19).
        """
        if self.mock_mode:
            conn = sqlite3.connect(self.sqlite_path)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("""
                SELECT project_name, folder_hash, timestamp, status, static_file_count, server_file_count
                FROM deployment_history
                ORDER BY timestamp DESC
            """)
            rows = cursor.fetchall()
            conn.close()

            projects_map: Dict[str, Dict[str, Any]] = {}
            for r in rows:
                pname = r["project_name"]
                if pname not in projects_map:
                    projects_map[pname] = dict(r)
            return list(projects_map.values())
        else:
            try:
                # Scan table for distinct projects
                response = self.table.scan()
                items = response.get("Items", [])
                projects_map = {}
                # Sort items by timestamp descending
                sorted_items = sorted(items, key=lambda x: x.get("timestamp", ""), reverse=True)
                for item in sorted_items:
                    pname = item.get("project_name")
                    if pname and pname not in projects_map:
                        projects_map[pname] = item
                return list(projects_map.values())
            except ClientError as e:
                print(f"DynamoDB scan error: {e}")
                return []
