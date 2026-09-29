# Imports the required library to read the txt files
from pathlib import Path

# Prints Hello World in the terminal
print("Hello, World!")

# Points to the folder containing hello.py and the member txt files
members_folder = Path(__file__).parent

# Sorts the files in order from member1.txt through member4.txt
member_files = sorted(members_folder.glob("member*.txt"))

# Reads each member file and adds the name to the group_members variable
group_members = [
    file.read_text(encoding="utf-8").strip()
    for file in member_files
]

# Prints the group member names in the terminal
print("Our group members are:", ", ".join(group_members))
