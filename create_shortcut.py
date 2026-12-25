from app import create_startmenu_shortcut_file

if __name__ == "__main__":
    res = create_startmenu_shortcut_file()
    if res.get("ok"):
        print(f"Created shortcut: {res['path']}")
    else:
        print(f"Failed: {res.get('error')}")
        raise SystemExit(1)
