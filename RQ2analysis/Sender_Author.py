import os
import sys
import textwrap

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from pathlib              import Path
from ietfdata.datatracker import *

#this takesa list of senders and finds the RFCs and the drafts they have authored 
#Counts number of documents authored and the date of thier first submission 
#will create a dictionary with the PID as the key and the author as True or False 
#inside the dictionary will be the key date, which is the date of the first authorship and number of authorships 
#this will find if the focument is an rfc or a draft as it says in the 