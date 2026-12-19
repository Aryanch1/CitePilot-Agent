"""CitePilot Agent desktop window. Author: Aryanmouli Cherupalli.

A small Tkinter research desk: command box, output pane, sources list,
briefing button and a speak button. Imports the engine cleanly and is
safe to import on a headless machine; the window only opens in main().
"""

import os

from agent import APP_NAME, CitePilot, speak


def build_window(agent=None):
    import tkinter as tk
    from tkinter import scrolledtext

    agent = agent or CitePilot(store_path=os.environ.get("CITEPILOT_STORE") or None)
    root = tk.Tk()
    root.title("%s Agent" % APP_NAME)
    root.geometry("920x640")
    root.configure(bg="#062A2E")

    header = tk.Label(
        root, text="%s  ·  research with citations" % APP_NAME,
        bg="#062A2E", fg="#F5C66B", font=("Segoe UI", 16, "bold"),
    )
    header.pack(anchor="w", padx=16, pady=(14, 2))
    mode_label = tk.Label(
        root, text="Mode: %s" % agent.mode, bg="#062A2E", fg="#9AD1C8",
        font=("Segoe UI", 10),
    )
    mode_label.pack(anchor="w", padx=16)

    body = tk.Frame(root, bg="#062A2E")
    body.pack(fill="both", expand=True, padx=16, pady=10)

    left = tk.Frame(body, bg="#0B3B40")
    left.pack(side="left", fill="y", padx=(0, 10))
    tk.Label(left, text="Sources", bg="#0B3B40", fg="#F5C66B",
             font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=10, pady=8)
    sources_box = tk.Listbox(left, width=34, height=22, bg="#0B3B40",
                             fg="#E8F4F2", borderwidth=0, highlightthickness=0)
    sources_box.pack(padx=10, pady=(0, 10))

    output = scrolledtext.ScrolledText(
        body, wrap="word", bg="#0B3B40", fg="#E8F4F2",
        font=("Segoe UI", 11), borderwidth=0,
    )
    output.pack(side="right", fill="both", expand=True)

    def refresh_sources():
        sources_box.delete(0, "end")
        for source in agent.state["sources"]:
            sources_box.insert("end", "[%s] %s" % (source["id"], source["title"]))
        if not agent.state["sources"]:
            sources_box.insert("end", "No sources yet")

    def show(text):
        output.insert("end", text + "\n\n")
        output.see("end")

    def run(command):
        command = (command or "").strip()
        if not command:
            return
        show("you> %s" % command)
        result = agent.handle(command)
        show("%s\n[%s] tool=%s verified=%s\n%s" % (
            result["plan"], result["mode"], result["tool"],
            result["verified"], result["reply"]))
        mode_label.configure(text="Mode: %s" % agent.mode)
        refresh_sources()

    entry_row = tk.Frame(root, bg="#062A2E")
    entry_row.pack(fill="x", padx=16, pady=(0, 14))
    entry = tk.Entry(entry_row, font=("Segoe UI", 12), bg="#0B3B40",
                     fg="#E8F4F2", insertbackground="#F5C66B", borderwidth=0)
    entry.pack(side="left", fill="x", expand=True, ipady=8)
    entry.focus_set()

    def submit():
        run(entry.get())
        entry.delete(0, "end")

    entry.bind("<Return>", lambda _event: submit())
    for label, action in (
        ("Ask", submit),
        ("Sample sources", lambda: run("sample sources")),
        ("Briefing", lambda: run("briefing")),
        ("Brief", lambda: run("brief")),
        ("Speak last", lambda: show(speak(output.get("end-6l", "end").strip()[:300]))),
    ):
        tk.Button(entry_row, text=label, command=action, bg="#F5C66B",
                  fg="#062A2E", borderwidth=0, padx=12, pady=8).pack(side="left", padx=(8, 0))

    refresh_sources()
    show("I am %s. Add sources, then ask. Every claim I make carries a "
         "citation, and I say plainly when your sources do not cover a "
         "question. Type help for commands." % APP_NAME)
    return root


def main():
    root = build_window()
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
