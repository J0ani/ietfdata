import argparse
import json
import tempfile
from pathlib import Path
from typing import Any

#This file can take in all the senders from sender_stats_all.py and ignore senders with 0 messages
#Take the PID and search for that person in affiliations.json 
#Take the organisations org number and search for that organisation in organisations.json
#choose one then add that to person_data.json under the pid with the key "affiliations" and the value being a dictionary with each organisations 
# there may be multiple and for each organisation dictionary the name of the organisation which can be looked up in organisations.json

from dateutil.relativedelta import relativedelta

from ietfdata.mailarchive3 import MailArchive

#loads in json objects 
def load_json(path: Path, label: str) -> dict[str, Any]:
    with path.open(encoding="utf-8") as input_file:
        try:
            data = json.load(input_file)
        except json.JSONDecodeError as error:
            raise ValueError(f"{label} file {path} contains invalid JSON: {error}") from error
    return data


def get_affiliations_for_person(
    pid: str,
    affiliations_by_pid: dict[str, Any],
    organisations_by_id: dict[str, Any],
) -> list[dict[str, str]]:
    if pid not in affiliations_by_pid:
        return []

    person_record = affiliations_by_pid[pid]
    if not isinstance(person_record, dict):
        raise ValueError(f"Affiliations entry for {pid} must be a JSON object")

    person_affiliations = person_record.get("affiliations")
    if not isinstance(person_affiliations, list):
        raise ValueError(f"Affiliations entry for {pid} must contain an affiliations list")

    resolved_affiliations: list[dict[str, str]] = []
    for index, affiliation in enumerate(person_affiliations):
        if not isinstance(affiliation, dict):
            raise ValueError(f"Affiliation {index} for {pid} must be a JSON object")

        organisation_id = affiliation.get("organisation")
        if not isinstance(organisation_id, str) or not organisation_id:
            raise ValueError(f"Affiliation {index} for {pid} has no valid organisation ID")

        start_date = affiliation.get("start_date")
        end_date = affiliation.get("end_date")
        if not isinstance(start_date, str) or not isinstance(end_date, str):
            raise ValueError(
                f"Affiliation {index} for {pid} must have string start_date and end_date"
            )

        if organisation_id not in organisations_by_id:
            raise ValueError(
                f"Organisation {organisation_id} from affiliation {index} for {pid} was not found"
            )

        organisation_record = organisations_by_id[organisation_id]
        if not isinstance(organisation_record, dict):
            raise ValueError(f"Organisation entry for {organisation_id} must be a JSON object")

        names = organisation_record.get("names")
        if not isinstance(names, list) or not names:
            raise ValueError(f"Organisation {organisation_id} must contain a non-empty names list")

        organisation_name = names[0]
        if not isinstance(organisation_name, str) or not organisation_name.strip():
            raise ValueError(f"Organisation {organisation_id} must have a non-empty first name")

        resolved_affiliations.append(
            {
                "organisation_id": organisation_id,
                "organisation_name": organisation_name,
                "start_date": start_date,
                "end_date": end_date,
            }
        )

    return resolved_affiliations


def write_person_data(path: Path, person_data: dict[str, Any]) -> None:
    if not path.name:
        raise ValueError(f"Output path must name a file: {path}")

    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as temporary_directory:
        temporary_path = Path(temporary_directory) / path.name
        with temporary_path.open("w", encoding="utf-8") as output_file:
            json.dump(person_data, output_file, indent=2, ensure_ascii=False)
            output_file.write("\n")
        temporary_path.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Add organisation affiliations to participant person data."
    )
    parser.add_argument("person_data", type=Path, help="Input people JSON file")
    parser.add_argument("affiliations", type=Path, help="Affiliations JSON file")
    parser.add_argument("organisations", type=Path, help="Organisations JSON file")
    parser.add_argument("output", type=Path, help="Output person data JSON file")
    args = parser.parse_args()

    output_path = args.output.resolve()
    protected_inputs = {args.affiliations.resolve(), args.organisations.resolve()}
    if output_path in protected_inputs:
        parser.error("output must not overwrite the affiliations or organisations input")

    try:
        person_data = load_json(args.person_data, "Person data")
        affiliations_by_pid = load_json(args.affiliations, "Affiliations")
        organisations_by_id = load_json(args.organisations, "Organisations")

        enriched_people: dict[str, Any] = {}
        for pid, person_record in person_data.items():
            if not isinstance(person_record, dict):
                raise ValueError(f"Person entry for {pid} must be a JSON object")

            enriched_person = person_record.copy()
            enriched_person["affiliations"] = get_affiliations_for_person(
                pid, affiliations_by_pid, organisations_by_id
            )
            enriched_people[pid] = enriched_person

        write_person_data(args.output, enriched_people)
    except (OSError, ValueError) as error:
        parser.error(str(error))

    print(f"Wrote affiliations for {len(enriched_people)} people to {args.output}")


if __name__ == "__main__":
    main()


