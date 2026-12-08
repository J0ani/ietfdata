#in this file we find active working groups and the amount of messages from each
#now we have the active ones and inactive ones 

import pandas as pd 

import os
import sys

from pathlib              import Path
from ietfdata.datatracker import *
from ietfdata.mailarchive3 import MailArchive

dt = DataTracker(DTBackendArchive("C:/Users/joani/Level-4/IETF_Data/ietfdata/archive/ietf-dt.sqlite"))
ma = MailArchive("C:/Users/joani/Level-4/IETF_Data/ietfdata/archive/ietf-ma.sqlite")


def active_wg_List(group: Group,inactive_wg: list[str] | None = None,active_wg: list[str] | None = None) -> list[str]:
    if active_wg is None:
        active_wg = []

    if dt.group_type_name(group.type).slug == "wg":
        if dt.group_state_from_slug( "active"):
            active_wg.append(group.acronym)
        else:
            inactive_wg.append(group.acronym)

    for child in dt.groups(
        parent=group,
    ):
        active_wg_List(child, inactive_wg, active_wg)

    return active_wg


def wgMessageCount(ListofGroups: list[str]) -> dict[str, int | None]:
    """Return each WG's archived message count, or None if no list exists."""
    mailing_lists = set(ma.mailing_list_names())
    message_counts: dict[str, int | None] = {}

    for wg in ListofGroups:
        if wg not in mailing_lists:
            message_counts[wg] = None
        else:
            message_counts[wg] = ma.mailing_list(wg).num_messages()

    print(message_counts)

wgs = active_wg_List(dt.group_from_acronym("ietf"))
counts = wgMessageCount(wgs)