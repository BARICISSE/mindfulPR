from __future__ import annotations

import base64
from urllib.parse import quote

import requests


COMMENT_MARKER = "<!-- mindfulpr:summary -->"


class GitHubClient:
    def __init__(self, token: str, repository: str, api_url: str = "https://api.github.com") -> None:
        self.repository = repository
        self.api_url = api_url.rstrip("/")
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            }
        )

    def list_pull_request_files(self, pr_number: int) -> list[dict]:
        files: list[dict] = []
        page = 1
        while True:
            response = self._request(
                "GET",
                f"/repos/{self.repository}/pulls/{pr_number}/files",
                params={"per_page": 100, "page": page},
            )
            batch = response.json()
            if not batch:
                break
            files.extend(batch)
            page += 1
        return files

    def get_file_content(self, file_path: str, ref: str) -> str:
        encoded_path = quote(file_path, safe="/")
        response = self._request(
            "GET",
            f"/repos/{self.repository}/contents/{encoded_path}",
            params={"ref": ref},
        )
        payload = response.json()
        if payload.get("encoding") != "base64" or "content" not in payload:
            return ""

        raw = payload["content"].replace("\n", "")
        decoded = base64.b64decode(raw)
        return decoded.decode("utf-8", errors="replace")

    def upsert_pr_comment(self, pr_number: int, body: str) -> None:
        for comment in self._list_issue_comments(pr_number):
            comment_body = comment.get("body", "")
            if COMMENT_MARKER in comment_body:
                self._request(
                    "PATCH",
                    f"/repos/{self.repository}/issues/comments/{comment['id']}",
                    json={"body": body},
                )
                return

        self._request(
            "POST",
            f"/repos/{self.repository}/issues/{pr_number}/comments",
            json={"body": body},
        )

    def _list_issue_comments(self, pr_number: int) -> list[dict]:
        comments: list[dict] = []
        page = 1
        while True:
            response = self._request(
                "GET",
                f"/repos/{self.repository}/issues/{pr_number}/comments",
                params={"per_page": 100, "page": page},
            )
            batch = response.json()
            if not batch:
                break
            comments.extend(batch)
            page += 1
        return comments

    def _request(self, method: str, path: str, **kwargs) -> requests.Response:
        url = f"{self.api_url}{path}"
        response = self.session.request(method=method, url=url, timeout=30, **kwargs)
        if response.status_code >= 400:
            raise RuntimeError(
                f"GitHub API request failed: {method} {path} => {response.status_code} {response.text}"
            )
        return response
