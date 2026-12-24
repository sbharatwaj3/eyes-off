from __future__ import annotations

from importlib import resources

import yaml
from pydantic import ValidationError

from on_loan.contracts import WorldData


class WorldLoadError(ValueError):
    """The scenario file is malformed; the message names the offending item."""


def parse_world(text: str) -> WorldData:
    """Safely parse and validate scenario YAML."""
    try:
        raw = yaml.safe_load(text)
    except (yaml.YAMLError, ValueError) as exc:
        raise WorldLoadError(f"invalid YAML: {exc}") from exc
    if not isinstance(raw, dict):
        raise WorldLoadError("scenario must be a mapping at the top level")
    try:
        data = WorldData.model_validate(raw)
    except ValidationError as exc:
        raise WorldLoadError(str(exc)) from exc
    _check_graph(data)
    return data


def load_world() -> WorldData:
    """Load the packaged sector9.yaml, independent of the working directory."""
    return parse_world(resources.files("on_loan.data").joinpath("sector9.yaml").read_text(encoding="utf-8"))


def _require(ok: bool, message: str) -> None:
    if not ok:
        raise WorldLoadError(message)


def _check_graph(data: WorldData) -> None:
    nodes = {n.id: n for n in data.nodes}
    _require(len(nodes) == len(data.nodes), f"duplicate node id in {[n.id for n in data.nodes]}")
    for name in (data.start_node, data.destination_node):
        _require(name in nodes, f"start or destination is a missing node: {name}")
    hazards = {h.tag for h in data.hazards}
    exit_ids: set[str] = set()
    cells: set[tuple[int, int]] = set()
    for node in data.nodes:
        cell = (node.grid_x, node.grid_y)
        _require(cell not in cells, f"{node.id}: duplicate grid position {cell}")
        cells.add(cell)
        directions = [e.direction for e in node.edges]
        _require(len(set(directions)) == len(directions), f"{node.id}: two exits in one direction")
        for edge in node.edges:
            where = f"{node.id} -> {edge.to_node}"
            _require(edge.exit_id not in exit_ids, f"{where}: duplicate exit id {edge.exit_id}")
            exit_ids.add(edge.exit_id)
            _require(edge.to_node in nodes, f"{where}: missing node {edge.to_node}")
            _require(
                not edge.hazard_tag or edge.hazard_tag in hazards,
                f"{where}: unknown hazard {edge.hazard_tag}",
            )
            back = [e for e in nodes[edge.to_node].edges if e.to_node == node.id]
            _require(bool(back), f"{where}: no return edge")
            _require(
                any(e.direction == edge.direction.opposite for e in back),
                f"{where}: return edge direction is not opposite",
            )
    for patrol in data.patrols:
        for here in patrol.waypoints:
            _require(here in nodes, f"patrol {patrol.id}: missing node {here}")
        # waypoints loop, so the last one must also connect back to the first
        for here, there in zip(patrol.waypoints, patrol.waypoints[1:] + patrol.waypoints[:1], strict=True):
            _require(
                here == there or any(e.to_node == there for e in nodes[here].edges),
                f"patrol {patrol.id}: {there} is not adjacent to {here}",
            )
    seen, frontier = {data.start_node}, [data.start_node]
    while frontier:
        for edge in nodes[frontier.pop()].edges:
            if edge.to_node not in seen:
                seen.add(edge.to_node)
                frontier.append(edge.to_node)
    _require(len(seen) == len(nodes), f"unreachable nodes: {sorted(set(nodes) - seen)}")
