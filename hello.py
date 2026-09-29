#Imports the required library to rad the txt files
from pathlib import Path

#Prints Hello World in the terminal
print("Hello, World!")

#Points to the branch with the member names
members_folder = Path(__file__).parent / "members"

#Strips the files for the name and adds it to the group_members variable
group_members = sorted(
    file.read_text().strip()
    for file in members_folder.glob("*.txt")
)

#Prints the group member names on the terminal
print("Our group members are:", ", ".join(group_members))
