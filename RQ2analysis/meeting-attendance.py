#this gets how many meetings an individual has attended and adds it to a file 
import json
import os
import sys
import csv

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from datetime             import timedelta
from collections          import defaultdict 
from ietfdata.datatracker import *

if len(sys.argv) != 3:
    print("Usage: python meeting-attendance.py archive/ietf_dt.sqlite data/meeting_attendance.json")
    sys.exit(1)

dt = DataTracker(DTBackendArchive(sys.argv[1]))


meetings_by_person = defaultdict(set)
names_by_person = {}

for attendance in dt.meeting_attendance():
    person = dt.person(attendance.person)
    session = dt.meeting_session(attendance.session)
    meeting = dt.meeting(session.meeting)

    if dt.meeting_type(meeting.type).slug != "ietf":
        continue

    names_by_person[person.id] = person.name
    meetings_by_person[person.id].add(meeting.number)

#the csv is sorted by meeting count descending and name alphabeticaly. 
with open(sys.argv[2], "w", newline="", encoding="utf-8") as outf:
    writer = csv.writer(outf)
    writer.writerow(["person_id", "name", "meetings_attended"])

    for person_id in sorted(
        meetings_by_person,
        key=lambda pid: (
            -len(meetings_by_person[pid]),
            names_by_person[pid].casefold(),
        ),
    ):
        writer.writerow([
            person_id,
            names_by_person[person_id],
            len(meetings_by_person[person_id]),
        ])