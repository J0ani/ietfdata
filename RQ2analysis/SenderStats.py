import csv
import json
import os
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from dateutil.relativedelta import relativedelta

from ietfdata.mailarchive3 import MailArchive


#creating a data class so we can buuild up a dictionary of the information we want to store 
@dataclass
class SenderStats:
    name: str
    message_ids: set[tuple[str, ...]] = field(default_factory=set)
    first: datetime | None = None
    last: datetime | None = None

def load_participants(path: Path) -> dict[str, list[tuple[int, str]]]:
    with path.open(encoding="utf-8") as participants_file:
        participants = json.load(participants_file)

    people_by_email: dict[str, list[tuple[int, str]]] = {}
    for participant_id, participant in participants.items():
        pid = int(participant_id[4:])
        name = next(
            (
                name.strip()
                for name in participant.get("names") or []
                if name.strip()
            ),
            "",
        )
        for email in participant.get("email") or []:
            normalized_email = email.strip().casefold()
            if normalized_email:
                people_by_email.setdefault(normalized_email, []).append(
                    (pid, name)
                )
    return people_by_email


def person_for_address(
    people_by_email: dict[str, list[tuple[int, str]]],
    address: str,
    cache: dict[str, tuple[tuple[int, str] | None, bool]],
) -> tuple[tuple[int, str] | None, bool]:
    normalized_address = address.strip().casefold()
    if normalized_address in cache:
        return cache[normalized_address]

    people = {
        pid: name
        for pid, name in people_by_email.get(normalized_address, [])
    }
    if len(people) == 1:
        pid, person_name = next(iter(people.items()))
        result = ((pid, person_name), False)
    else:
        result = (None, len(people) > 1)

    cache[normalized_address] = result
    return result

#creating calendar months so can calcualte how many months 
def calendar_months(first: datetime, last: datetime) -> int:
    difference = relativedelta(last, first)
    return difference.years * 12 + difference.months

#this functiion looks at the names in the mailing list and if there is a message from that unique sender 
#then categorieses them as resolved, ambiguous or unresolved 
#every resolved person should have an id and a name as outlined in person for address 
#we add the id to sender stats and the adress to unresolved or ambiguous 
#we use set() to make sure there are not duplicates 
def collect_sender_stats(
    people_by_email: dict[str, list[tuple[int, str]]],
    ma: MailArchive,
) -> tuple[dict[int, SenderStats], int, int, int, int]:
    stats: dict[int, SenderStats] = {}
    person_cache: dict[str, tuple[tuple[int, str] | None, bool]] = {}
    unresolved_addresses: set[str] = set()
    ambiguous_addresses: set[str] = set()
    missing_from = 0
    invalid_from = 0

    for mailing_list_name in ma.mailing_list_names():
        mailing_list = ma.mailing_list(mailing_list_name)
        for envelope in mailing_list.messages():
            try:
                sender = envelope.from_()
            except RuntimeError:
                invalid_from += 1
                continue
            if sender is None:
                missing_from += 1
                continue

            sender_address = sender.addr_spec.strip().casefold()
            resolved_person, is_ambiguous = person_for_address(
                people_by_email, sender_address, person_cache
            )
            if resolved_person is None:
                if is_ambiguous:
                    ambiguous_addresses.add(sender_address)
                else:
                    unresolved_addresses.add(sender_address)
                continue

            pid, person_name = resolved_person
            if pid not in stats:
                stats[pid] = SenderStats(name=person_name)

            entry = stats[pid]
            message_id = envelope.message_id()
            if message_id and message_id.strip():
                message_key = ("message-id", message_id.strip())
            else:
                message_key = (
                    "envelope",
                    mailing_list_name,
                    str(envelope.uidvalidity()),
                    str(envelope.uid()),
                )
            entry.message_ids.add(message_key)

            message_date = envelope.date()
            if message_date is not None:
                if entry.first is None or message_date < entry.first:
                    entry.first = message_date
                if entry.last is None or message_date > entry.last:
                    entry.last = message_date

    return (stats, len(unresolved_addresses), len(ambiguous_addresses), missing_from, invalid_from)


def write_sender_stats(
    output_path: Path,
    stats: dict[int, SenderStats],
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as output_file:
        writer = csv.writer(output_file)
        writer.writerow([
            "PID",
            "person",
            "number_of_messages",
            "first_message",
            "last_message",
            "months_between",
        ])

        for pid, entry in sorted(
            stats.items(),
            key=lambda item: (item[1].name.casefold(), item[0]),
        ):
            first = entry.first
            last = entry.last
            months = (calendar_months(first, last)
                if first is not None and last is not None
                else ""
            )
            writer.writerow([
                pid,
                entry.name,
                len(entry.message_ids),
                first.isoformat() if first is not None else "",
                last.isoformat() if last is not None else "",
                months,
            ])



def main() -> None:
    if len(sys.argv) != 4:
        print(
            "Usage: python SenderStats.py <participants.json> <ietf-mailarchive.sqlite> <output.csv>"
        )
        sys.exit(1)

    participants_path = Path(sys.argv[1])
    mailarchive_path = Path(sys.argv[2])
    output_path = Path(sys.argv[3])

    if not participants_path.is_file():
        raise FileNotFoundError(f"Participants file not found: {participants_path}")
    if not mailarchive_path.is_file():
        raise FileNotFoundError(f"Mail archive not found: {mailarchive_path}")

    people_by_email = load_participants(participants_path)
    ma = MailArchive(str(mailarchive_path))

    (
        stats,
        unresolved_count,
        ambiguous_count,
        missing_from,
        invalid_from,
    ) = collect_sender_stats(people_by_email, ma)
    write_sender_stats(output_path, stats)

    print(f"Wrote {len(stats)} people to {output_path}")
    print(
        f"Skipped {unresolved_count} sender addresses with no participants.json match"
    )
    print(f"Skipped {ambiguous_count} sender addresses linked to multiple people")
    print(f"Skipped {missing_from} messages without a usable From address")
    print(f"Skipped {invalid_from} messages with an invalid From address")


if __name__ == "__main__":
    main()


