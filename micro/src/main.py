from util import file_exists
entry_script = "/full_script.py"
if(file_exists(entry_script)):
    exec(open(entry_script).read())