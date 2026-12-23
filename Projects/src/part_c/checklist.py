"""Application checklist interface for the team's controller and UI."""

def build_checklist(program_id, requirements, progress):
    """Return checklist items from requirement records and saved counts.

    Each requirement has id, name, required_count, required and source_url.
    Progress maps requirement ids to nonnegative completed counts.
    """
    items = []
    for requirement in requirements:
        item_id = requirement["id"]
        target = requirement.get("required_count", 1)
        if not isinstance(target, int) or isinstance(target, bool) or target < 1:
            raise ValueError(f"Invalid required_count for {item_id}")
        count = progress.get(item_id, 0)
        if not isinstance(count, int) or isinstance(count, bool) or count < 0:
            raise ValueError(f"Invalid progress for {item_id}")
        items.append({
            "id": item_id,
            "name": requirement["name"],
            "required": requirement.get("required", True),
            "required_count": target,
            "completed_count": count,
            "completed": count >= target,
            "source_url": requirement.get("source_url", ""),
        })
    return {"program_id": program_id, "items": items}
