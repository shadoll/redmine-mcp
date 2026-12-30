import re
from mcp.server.fastmcp.exceptions import ToolError


def project_path(project_id: str) -> str:
    """The URL segment of a project. Other characters could reach other endpoints."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", project_id):
        raise ToolError("Not a valid project_id. Use the numeric ID or the identifier of the project.")
    return f"/projects/{project_id}"
