import json
from ..mcp import mcp
from ..client import _get
from ..validate import project_path


@mcp.tool()
def search(
    query: str,
    project_id: str = "",
    scope: str = "all",
    issues: bool = True,
    wiki_pages: bool = True,
    news: bool = False,
    documents: bool = False,
    changesets: bool = False,
    messages: bool = False,
    projects: bool = False,
    titles_only: bool = False,
    open_issues: bool = False,
    attachments: bool = False,
    limit: int = 25,
    offset: int = 0,
) -> str:
    """
    Search Redmine by keyword across multiple resource types.

    Args:
        query:        Search keyword(s)
        project_id:   Limit search to a specific project (ID or slug); empty = global
        scope:        "all" (all projects) or "my_projects" (only projects I'm member of)
        issues:       Include issues in results (default True)
        wiki_pages:   Include wiki pages in results (default True)
        news:         Include news in results
        documents:    Include documents in results
        changesets:   Include changesets/commits in results
        messages:     Include forum messages in results
        projects:     Include projects in results
        titles_only:  Search in titles/subjects only (skip descriptions/content)
        open_issues:  Return open issues only
        attachments:  Search inside attachment names/content
        limit:        Max results (1–100, default 25)
        offset:       Pagination offset
    """
    path = f"{project_path(project_id)}/search.json" if project_id else "/search.json"
    params: dict = {"q": query, "all_words": 1, "limit": min(limit, 100), "offset": offset}
    if scope == "my_projects" and not project_id:
        params["scope"] = scope
    # Redmine reads each value that is not blank as true: send only the selected flags.
    flags = {
        "titles_only": titles_only, "open_issues": open_issues, "attachments": attachments,
        "issues": issues, "wiki_pages": wiki_pages, "news": news, "documents": documents,
        "changesets": changesets, "messages": messages, "projects": projects,
    }
    params.update({name: 1 for name, on in flags.items() if on})

    data = _get(path, params=params)
    results = data.get("results", [])
    total = data.get("total_count", len(results))
    return json.dumps({"total": total, "results": results}, ensure_ascii=False, indent=2)
