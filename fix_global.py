import sys
filepath = r"E:\Ph.D_Folder\PECVD-Ge\codex_agent\lumerical_mcp_server.py"
with open(filepath, "r", encoding="utf-8-sig") as f:
    content = f.read()

# Remove duplicate global declarations in handler bodies
content = content.replace(
    'elif name == "export_data":\n            global _last_result',
    'elif name == "export_data":'
)
content = content.replace(
    'elif name == "charge_get_result":\n            global _last_result',
    'elif name == "charge_get_result":'
)

# Add global at top of function
old_func = 'def handle_tool_call(name, args):\n    """Execute a tool. Returns (ok, result_text)."""\n    ok, err_msg, ses = sessions.require()'
new_func = 'def handle_tool_call(name, args):\n    """Execute a tool. Returns (ok, result_text)."""\n    global _last_result\n    ok, err_msg, ses = sessions.require()'
if old_func in content:
    content = content.replace(old_func, new_func)
    print("GLOBAL DECLARATION ADDED")
else:
    print("FUNCTION NOT FOUND, checking...")
    idx = content.find("def handle_tool_call")
    if idx >= 0:
        print(repr(content[idx:idx+200]))

with open(filepath, "w", encoding="utf-8") as f:
    f.write(content)
print("DONE")
