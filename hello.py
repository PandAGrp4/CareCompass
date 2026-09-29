# Imports the required library to read the txt files
from pathlib import Path

# Prints Hello World in the terminal
print("Hello, World!")

# Points to the folder containing hello.py and the member txt files
members_folder = Path(__file__).parent

# Reads each member file and adds the name to the group_members variable
group_members = sorted(
    file.read_text(encoding="utf-8").strip()
    for file in members_folder.glob("member*.txt")
)

# Prints the group member names in the terminal
print("Our group members are:", ", ".join(group_members))
