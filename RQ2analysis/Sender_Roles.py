import os,sys,re, json,html,tempfile,argparse
from collections import defaultdict 
from pathlib  import Path 


sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from ietfdata.datatracker import DataTracker, DTBackendArchive
from ietfdata.datatracker_types import PersonURI

#It forms a dictionary with PID as the key and looks for AD or WGC 
#For WGC and AD if they have been in that position there will be a startdate to the first date they took the role for any group
#and a list of all the groups they have been in that role for.
#if person hasnt been a WGC or a AD then the values inside the dictionary will be None for startdate and an empty list for groups

#getting PID and putting it in the format  "PID:109130", this is the format in participants.json 
def pid_key(person_uri: PersonURI) -> str:
    if person_uri.uri is None:
        raise ValueError("Person URI is missing its URI value")

    pid = int(person_uri.uri.rstrip("/").rsplit("/", 1)[-1])
    return f"PID:{pid:06d}"

#this function takes a slug for role and the datatracker returning a dictionary with pid as key 
def collect_role_assignments(dt: DataTracker, role_slug: str,) -> dict[str,list[dict[str,str|None]]]:
    role_name = dt.role_name_from_slug(role_slug)
    if role_name is None: 
        raise ValueError(f"Unknown {role_slug}")
    
    role_assignments: dict[str,set[tuple[str,str|None]]] = defaultdict(set)
    for role in dt.group_roles(name=role_name):
        pid = pid_key(role.person)
        group = dt.group(role.group)
        if role_slug == "chair" and dt.group_type_name(group.type).slug != "wg":
            continue
        role_assignments[pid].add((group.acronym, None))

    for role in dt.group_role_histories(name=role_name):
        pid= pid_key(role.person)
        group_history = dt.group_history(role.group)
        if role_slug == "chair" and dt.group_type_name(group_history.type).slug != "wg":
            continue 
        group_date = None 
        if role_slug == "ad" :
            group_date = group_history.time.date().isoformat()
        role_assignments[pid].add((group_history.acronym, group_date))
    return {
        pid: [ {"group" : group, "group_date": group_date}
              for group,group_date in sorted(
                  person_assignments,
                  key = lambda assignment: (
                      assignment[0].casefold(),
                      assignment[1] or "",
                  )
                ) 
            ] for pid, person_assignments in role_assignments.items()
        }

# this is a helper function to allow us to have a list of new and old names to get date of when chair changed 
def parse_chair_change(description: str) -> tuple[set[str], set[str]] | None:
    prefix = "Chairs changed to"
    if not description.startswith(prefix):
        return None
    payload = description[len(prefix):].lstrip()
    marker = "</b> from "
    if not payload.startswith("<b>") or marker not in payload:
        raise ValueError(f"Unexpected chair-change event format: {description!r}")

    new_text, old_text = payload[3:].split(marker, 1)

    def names(text: str) -> set[str]:
        text = html.unescape(text)
        text = re.sub(r"<[^>]*>", "", text)
        return {
            " ".join(part.casefold().split())
            for part in text.split(",")
            if part.strip()
         }
    return names(new_text), names(old_text)


# we parse the dict created in collect_role_assignments with roles and pids to this function, and find new and old names 
# we do a comparison of the dates in new names and old names to find the date of when somone became a wgc 
# This is done by looking at the event.type info_changed to see the change of chair 
def collect_chair_dates(dt: DataTracker, chair_assignments: dict[str, list[dict[str, str | None]]], person_data: dict,)  -> dict[tuple[str, str], set[str]]:
    names_to_pids: dict[str, set[str]] = defaultdict(set)
    for person_id in chair_assignments:
        numeric_pid = int(person_id[4:])
        person = dt.person(PersonURI(uri=f"/api/v1/person/person/{numeric_pid}/"))
        names = [person.name ]
        if person.name_from_draft: names.append(person.name_from_draft)
        for name in names: 
            names_to_pids[name].add(person_id)

    group_acronyms ={ assignment["group"] 
                     for assignments in chair_assignments.values()
                     for assignment in assignments}
    
    dates: dict[tuple[str,str], set[str]] = defaultdict(set) 
    many_to_one_pid : dict[str, list[str]]
    for acronym in group_acronyms:
        group = dt.group_from_acronym(acronym)
        if group is None: raise ValueError(f"Cannot find group with acronym {acronym!r}")
        for event in dt.group_events(group = group):
            if event.type != "info_changed" : continue 
            change = parse_chair_change(event.desc)
            if change is None :  continue 
            new_names, old_names = change 
            for name in new_names - old_names: 
                matching_pids = names_to_pids.get(name,set())
                if len(matching_pids) > 1: 
                    many_to_one_pid.add((name,matching_pids))
                person_id = next(iter(matching_pids))
                has_group_role = any (
                    assignment["group"] == acronym
                    for assignment in chair_assignments[person_id]
                )
                if has_group_role: dates[(person_id, acronym)].add(event.time.date().isoformat())

    return dict(dates) 

#this function associates working groups with a date, looks up the date by pid and group from chair dates
#Is this necessary 
def role_entries(
    person_id: str,
    assignments: list[dict[str, str | None]],
    chair_dates: dict[tuple[str, str], set[str]] | None = None,
) -> list[dict[str, str | None]]:
    dates_by_group: dict[str, set[str | None]] = defaultdict(set)

    if chair_dates is None:
        for assignment in assignments:
            dates_by_group[assignment["group"]].add(assignment["group_date"])
    else:
        for assignment in assignments:
            group = assignment["group"]
            dates = chair_dates.get((person_id, group))
            dates_by_group[group].update(dates or {None})

    return [
        {"group": group, "group_date": group_date}
        for group, group_dates in sorted(dates_by_group.items())
        for group_date in sorted(group_dates, key=lambda value: value or "")
    ]

def build_person_data( person_data: dict, chair_assignments: dict[str, list[dict[str,str| None]]],
                      ad_assignments: dict[str,list[dict[str,str| None]]],
                      chair_dates: dict[tuple[str, str], set[str]],
                      ) ->  dict: 
    enriched_ppl = {} 
    for person_id, record in person_data.items():
        if not isinstance(record,dict): raise ValueError(f"person entry for {person_id} must be an object")
        enriched_record = record.copy()
        enriched_record["Working group chair"] = role_entries(
            person_id, 
            chair_assignments.get(person_id, []), 
            chair_dates,
        )
        enriched_record["Area director"] = role_entries (
            person_id,
            ad_assignments.get(person_id,[]),
        )
        enriched_ppl[person_id] = enriched_record
    return enriched_ppl

def load_person_data(path: Path) -> dict:
    with path.open(encoding="utf-8") as input_file:
        try:
            data = json.load(input_file)
        except json.JSONDecodeError as error:
            raise ValueError(f"Invalid person-data JSON in {path}: {error}") from error

    if not isinstance(data, dict):
        raise ValueError(f"Person-data file {path} must contain a JSON object")

    return data


def write_person_data(path: Path, person_data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(dir=path.parent) as temp_dir:
        temp_path = Path(temp_dir) / path.name
        with temp_path.open("w", encoding="utf-8") as output_file:
            json.dump(person_data, output_file, indent=2, ensure_ascii=False)
            output_file.write("\n")
        temp_path.replace(path)

'''
def main() -> None:
    parser = argparse.ArgumentParser(
        description="Add chair and area-director roles to person data."
    )
    parser.add_argument("person_data", type=Path, help="Input person-data JSON")
    parser.add_argument("archive", type=Path, help="Datatracker SQLite archive")
    parser.add_argument("output", type=Path, help="Output person-data JSON")
    args = parser.parse_args()

    if args.output.resolve() == args.archive.resolve():
        parser.error("Output must not overwrite the Datatracker archive")

    try:
        person_data = load_person_data(args.person_data)
        dt = DataTracker(DTBackendArchive(str(args.archive)))

        chair_assignments = collect_role_assignments(dt, "chair")
        ad_assignments = collect_role_assignments(dt, "ad")
        chair_dates = collect_chair_dates(dt, chair_assignments, person_data)

        enriched_people = build_person_data(
            person_data,
            chair_assignments,
            ad_assignments,
            chair_dates,
        )
        write_person_data(args.output, enriched_people)
    except (OSError, ValueError) as error:
        parser.error(str(error))

    print(f"Wrote role data for {len(enriched_people)} people to {args.output}")


if __name__ == "__main__":
    main()

'''

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Add chair and area-director roles to person data."
    )
    parser.add_argument("person_data", type=Path, help="Input person-data JSON")
    parser.add_argument("archive", type=Path, help="Datatracker SQLite archive")
    args = parser.parse_args()

    try:
        person_data = load_person_data(args.person_data)
        dt = DataTracker(DTBackendArchive(str(args.archive)))

        chair_assignments = collect_role_assignments(dt, "chair")
        ad_assignments = collect_role_assignments(dt, "ad")
        chair_dates = collect_chair_dates(dt, chair_assignments, person_data)

        enriched_people = build_person_data(
            person_data,
            chair_assignments,
            ad_assignments,
            chair_dates,
        )
    except (OSError, ValueError) as error:
        parser.error(str(error))

    print(json.dumps(enriched_people, indent=2, ensure_ascii=False))