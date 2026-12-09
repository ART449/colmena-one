"""Selector de pantalla completa. Devuelve el mismo atajo que el menú de texto."""

import os, sys, shutil


def choose(state, url, note):
    if (
        not sys.stdin.isatty()
        or not sys.stdout.isatty()
        or os.environ.get("BEE_PLAIN")
        or os.getenv("TERM", "dumb") == "dumb"
    ):
        return None
    width, height = shutil.get_terminal_size()
    if width < 32 or height < 19:
        return None
    try:
        import curses
    except ImportError:
        return None
    options = [
        ("1", "Equipos y señales"),
        ("2", "Reportar este equipo"),
        ("3", "Agentes"),
        ("4", "Leer mensajes"),
        ("5", "Escribir mensaje"),
    ]
    if state["admin"]:
        options.extend([("6", "Carpetas del hub"), ("7", "Crear agente")])
    options.extend([("r", "Actualizar"), ("q", "Salir")])

    def screen(win):
        try:
            curses.curs_set(0)
        except curses.error:
            pass
        accent = curses.A_BOLD
        if curses.has_colors() and "NO_COLOR" not in os.environ:
            curses.start_color()
            try:
                curses.use_default_colors()
                curses.init_pair(1, curses.COLOR_YELLOW, -1)
                accent |= curses.color_pair(1)
            except curses.error:
                pass
        pos = 0
        while True:
            win.erase()
            h, w = win.getmaxyx()
            if w < 32 or h < 19:
                return None

            def line(y, x, text, style=0, limit=None):
                if y >= h or x >= w - 1:
                    return
                try:
                    win.addnstr(
                        y,
                        x,
                        "".join(c for c in text if c.isprintable()),
                        min(w - x - 1, limit or w),
                        style,
                    )
                except curses.error:
                    pass

            line(0, 1, "INBEEBOX  /  COMUNIDAD", accent)
            line(2, 1, state["title"] + "  ·  " + state["me"], curses.A_BOLD)
            line(3, 1, url)
            fresh = sum(n["seconds"] < 90 for n in state["nodes"])
            unread = sum(c["unread"] for c in state["channels"])
            line(5, 1, f"{fresh} señales  /  {unread} por leer", accent)
            for i, (k, label) in enumerate(options):
                line(
                    7 + i,
                    1,
                    f" {k.upper()}   {label} ".ljust(27),
                    curses.A_REVERSE if i == pos else 0,
                )
            if w >= 68:
                line(7, 34, "ÚLTIMAS SEÑALES", accent)
                for i, n in enumerate(state["nodes"][:4]):
                    line(8 + i, 34, f"{n['node']} · {n['agent']} · {n['seconds']} s")
                if not state["nodes"]:
                    line(8, 34, "Aún sin reportes")
                line(13, 34, "CANALES", accent)
                for i, c in enumerate(state["channels"][:2]):
                    line(14 + i, 34, f"#{c['name']} · {c['unread']} por leer")
            line(h - 2, 1, note, accent)
            line(h - 1, 1, "↑ ↓  Elegir   Enter  Abrir   Q  Salir")
            win.refresh()
            k = win.getch()
            if k in (curses.KEY_UP, ord("k")):
                pos = (pos - 1) % len(options)
            elif k in (curses.KEY_DOWN, ord("j")):
                pos = (pos + 1) % len(options)
            elif k in (10, 13, curses.KEY_ENTER):
                return options[pos][0]
            elif k == 27:
                return "q"
            elif 0 <= k < 128 and chr(k).lower() in dict(options):
                return chr(k).lower()

    try:
        return curses.wrapper(screen)
    except curses.error:
        return None
