import argparse
import json
import os
import sys
from pathlib import Path
from typing import Iterator

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from ietfdata.datatracker import DataTracker, DTBackendArchive, Group


def working_groups(dt: DataTracker) -> Iterator[Group]:
    iesg = dt.group_from_acronym("iesg")
    wg_type = dt.group_type_name_from_slug("wg")

    for area in dt.groups(parent=iesg):
        for group in dt.groups(parent=area):
            if dt.group_type_name(group.type) == wg_type:
                yield group


def find_area(dt: DataTracker, area_name: str) -> Group | None:
    if area_name == "None":
        return None

    areas = list(
        dt.groups(parent=dt.group_from_acronym("iesg"), name=area_name)
    )
    if len(areas) == 1:
        return areas[0]

    raise RuntimeError(f"Cannot find IETF area named {area_name!r}")


def build_area_history(dt: DataTracker) -> dict[str, list[dict[str, str | None]]]:
    area_history: dict[str, list[dict[str, str | None]]] = {}

    for wg in working_groups(dt):
        if wg.parent is None:
            raise RuntimeError(f"Working group {wg.acronym!r} has no parent")

        current_area = dt.group(wg.parent)
        if current_area is None:
            raise RuntimeError(
                f"Cannot find current parent of working group {wg.acronym!r}"
            )

        previous_time: str | None = None
        previous_area: str | None = None
        history: list[dict[str, str | None]] = []

        for event in dt.group_events(group=wg):
            event_time = event.time.strftime("%Y-%m-%d")
            if (
                event.type != "info_changed"
                or not event.desc.startswith("Group parent changed to <b>")
            ):
                continue

            new_area_end = event.desc.find("</b>")
            if new_area_end == -1:
                raise RuntimeError(
                    f"Cannot parse parent-change event for {wg.acronym}: "
                    f"{event.desc}"
                )

            new_area_name = event.desc[27:new_area_end]
            new_area = find_area(dt, new_area_name)

            old_area_name: str | None = None
            old_area: Group | None = None
            if "</b> from " in event.desc:
                old_area_start = event.desc.find("</b> from ") + 10
                old_area_name = event.desc[old_area_start:]
                old_area = find_area(dt, old_area_name)

            if previous_area is None and old_area is not None:
                previous_area = old_area.acronym

            history.append({
                "from": previous_time,
                "to": event_time,
                "area": previous_area,
            })

            previous_area = (
                new_area.acronym if new_area is not None else None
            )
            previous_time = event_time

        history.append({
            "from": previous_time,
            "to": None,
            "area": current_area.acronym,
        })
        area_history[wg.acronym] = history

    return area_history


def main() -> int:
    repo_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(
        description="Create a JSON history of IETF working groups and areas."
    )
    parser.add_argument(
        "database",
        help="Path to the IETF Datatracker SQLite archive.",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=repo_root / "ietf_wg_areas.json",
        help="Output JSON path (default: <ietfdata>/ietf_wg_areas.json).",
    )
    args = parser.parse_args()

    database = Path(args.database).expanduser()
    if not database.is_file():
        parser.error(f"Database does not exist: {database}")

    output = args.output.expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)

    dt = DataTracker(DTBackendArchive(str(database)))
    area_history = build_area_history(dt)

    with output.open("w", encoding="utf-8") as output_file:
        json.dump(area_history, output_file, indent=3)
        output_file.write("\n")

    print(f"Wrote {len(area_history)} working groups to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
