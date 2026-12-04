"""Trace eligible links from a seed and return the supporting local observations."""

from collections import deque
from dataclasses import asdict

from scamsutra.world import World, normalize_seed


DISTINCTIVE_RELATIONS = {
    "presented_certificate": ("high", "fictional certificate", 3),
    "payment_to": ("high", "fictional payment handle", 3),
    "listed_phone": ("medium", "fictional contact number", 3),
}
CONTEXT_REASONS = {
    "hosted_on": "Shared hosting can serve unrelated domains and is shown for context.",
    "uses_kit": "A page kit can be reused across unrelated campaigns and is shown for context.",
    "embeds_tracker": "A tracking ID can appear across unrelated pages and is shown for context.",
}


def _make_link(key, observations, world):
    subject, relation, obj = key
    confidence = "low"
    if relation in CONTEXT_REASONS:
        reason = CONTEXT_REASONS[relation]
    else:
        rating, clue, limit = DISTINCTIVE_RELATIONS[relation]
        domain_count = len(world.neighbors[obj])
        if domain_count <= limit:
            confidence = rating
            reason = (
                f"The domain was observed with this {clue}. "
                f"It appears on {domain_count} distinct domain(s) in this world."
            )
        else:
            reason = (
                f"This {clue} appears on {domain_count} distinct domains, "
                f"above the limit of {limit}, and is shown for context."
            )
    return {
        "id": f"e:{subject}:{relation}:{obj}",
        "from_id": subject,
        "to_id": obj,
        "relation": relation,
        "reason": reason,
        "confidence": confidence,
        "context_only": confidence == "low",
        "evidence": [
            {
                "observation_id": observation.id,
                "source_ref": observation.source_ref,
                "observed_at": observation.observed_at,
            }
            for observation in observations
        ],
    }


def _search(seed_id, adjacency, high_only=False):
    paths = {seed_id: []}
    queue = deque([seed_id])
    while queue:
        current = queue.popleft()
        for neighbor, link in adjacency[current]:
            if neighbor in paths or (high_only and link["confidence"] != "high"):
                continue
            paths[neighbor] = [*paths[current], link["id"]]
            queue.append(neighbor)
    return paths


def investigate(seed: str, world: World) -> dict:
    """Return the seed, associated indicators, links, and observation provenance."""
    result = {"status": "invalid_seed", "seed": None, "indicators": [], "links": []}
    key = normalize_seed(seed)
    if key is None:
        return result
    seed_id = world.seeds.get(key)
    if seed_id is None:
        result["status"] = "unknown_seed"
        return result

    links = []
    adjacency = {identifier: [] for identifier in world.indicators}
    for edge, observations in sorted(world.observations.items()):
        link = _make_link(edge, observations, world)
        links.append(link)
        if not link["context_only"]:
            subject, _, obj = edge
            adjacency[subject].append((obj, link))
            adjacency[obj].append((subject, link))

    paths = _search(seed_id, adjacency)
    high_paths = _search(seed_id, adjacency, high_only=True)
    visible = set(paths)
    for link in links:
        source, target = link["from_id"], link["to_id"]
        if source in paths or target in paths:
            result["links"].append(link)
            visible.update((source, target))

    result["status"] = "ok"
    result["seed"] = asdict(world.indicators[seed_id])
    for identifier in [seed_id, *sorted(visible - {seed_id})]:
        confidence = None
        path = []
        if identifier != seed_id:
            if identifier in high_paths:
                confidence = "high"
                path = high_paths[identifier]
            elif identifier in paths:
                confidence = "medium"
                path = paths[identifier]
        result["indicators"].append({
            **asdict(world.indicators[identifier]),
            "path_edge_ids": path,
            "association_confidence": confidence,
        })
    return result
